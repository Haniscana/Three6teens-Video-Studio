#!/usr/bin/env python3
"""
patch_v5_thumbnail.py
=====================
Fixes two bugs causing pipeline crash after successful video render.

BUG 1 — ProfessionalThumbnailComposer.compose_thumbnail() missing (CRITICAL)
  File: professional_thumbnail_engine.py
  Error: AttributeError: 'ProfessionalThumbnailComposer' object has no attribute 'compose_thumbnail'
  Root cause: The method is called at line ~2159 but was never defined in the class.
  Fix: Add the missing async compose_thumbnail() method at the end of the class,
       before the ProfessionalThumbnailEngine class begins.

BUG 2 — traceback.print_exc() crashes on bad UTF-8 bytes (CRITICAL)
  File: intelligent_orchestrator.py
  Error: UnicodeDecodeError: 'utf-8' codec can't decode byte 0xef in position 25
  Root cause: Python's traceback formatter tries to decode source lines as UTF-8
              when formatting an exception. If the source file or a string in the
              traceback contains an incomplete UTF-8 sequence, the formatter itself
              crashes, swallowing the original error and preventing upload.
  Fix: Replace bare traceback.print_exc() in the top-level pipeline handler with
       a Unicode-safe wrapper that catches decode errors without crashing.
"""

import shutil, ast, sys
from datetime import datetime
from pathlib import Path

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
results = []

def log(fix_id, success, detail=""):
    icon = "\u2705" if success else "\u26a0\ufe0f "
    print(f"[{fix_id}] {icon} {'APPLIED' if success else 'SKIPPED'}: {detail}")
    results.append((fix_id, success, detail))

def patch_file(filepath, patches):
    if not filepath.exists():
        for fix_id, _, _, detail in patches:
            log(fix_id, False, f"{filepath.name} not found")
        return False
    backup = filepath.with_suffix(f".py.bak_{TIMESTAMP}")
    shutil.copy2(filepath, backup)
    print(f"  Backup: {backup.name}")
    code = filepath.read_text(encoding="utf-8")
    for fix_id, old, new, detail in patches:
        if old in code:
            code = code.replace(old, new, 1)
            log(fix_id, True, detail)
        else:
            log(fix_id, False, f"Target not found — {detail}")
    filepath.write_text(code, encoding="utf-8")
    try:
        ast.parse(code)
        print(f"  Syntax OK: {filepath.name}\n")
        return True
    except SyntaxError as e:
        print(f"  Syntax FAILED: {e}")
        shutil.copy2(backup, filepath)
        print(f"  Restored from backup\n")
        return False

# ---------------------------------------------------------------------------
# BUG 1 — Add compose_thumbnail to ProfessionalThumbnailComposer
# ---------------------------------------------------------------------------
# The method is inserted just before the closing of the class — the marker is
# the last method _render_word_glow, followed by the blank line and the next
# class definition separator comment.

COMPOSE_METHOD = '''\
    async def compose_thumbnail(
        self,
        background_url: Optional[str],
        concept,
        topic: str,
        image_provider: str = "unknown",
    ):
        """
        Public entry point called by ProfessionalThumbnailEngine.generate_thumbnails().

        Downloads (or generates gradient) background, runs the full rendering
        pipeline, saves JPEG, and returns (filepath, meta_dict).

        Returns
        -------
        (str | None, dict)
            filepath  — absolute path to the saved JPEG, or None on failure
            meta      — dict with at least 'generation_time_ms'
        """
        import time as _time
        import re as _re
        import aiohttp as _aiohttp

        _t0 = _time.perf_counter()

        try:
            # ── 1. Acquire background image ──────────────────────────────────
            bg_img = None

            if background_url and background_url.startswith("http"):
                try:
                    _to = _aiohttp.ClientTimeout(total=15, connect=5)
                    _ua = (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"
                    )
                    async with _aiohttp.ClientSession() as _sess:
                        async with _sess.get(
                            background_url,
                            headers={"User-Agent": _ua},
                            timeout=_to,
                        ) as _resp:
                            if _resp.status == 200:
                                _raw = await _resp.read()
                                import numpy as _np
                                import cv2 as _cv2
                                _arr = _np.frombuffer(_raw, dtype=_np.uint8)
                                bg_img = _cv2.imdecode(_arr, _cv2.IMREAD_COLOR)
                except Exception as _dl_err:
                    logger.warning(
                        "compose_thumbnail: background download failed (%s) — using gradient",
                        _dl_err,
                    )

            if bg_img is None:
                # Gradient fallback — colour driven by concept emotion
                _color_map = {
                    "fear": "#1a0000", "urgency": "#1a0a00",
                    "curiosity": "#000d1a", "hope": "#001a0d",
                    "excitement": "#1a1000", "mystery": "#0d001a",
                }
                _hex = _color_map.get(getattr(concept, "emotion", ""), "#1a1a2e")
                bg_img = self._gradient_background(_hex)

            import cv2
            import numpy as np

            # ── 2. Resize to YouTube thumbnail dimensions ─────────────────────
            composed = cv2.resize(bg_img, (self.WIDTH, self.HEIGHT))

            # ── 3. Full rendering pipeline ────────────────────────────────────
            composed = self._apply_dark_overlay(composed, concept)
            composed = self._apply_clahe_contrast(composed)
            composed = self._render_context_overlay(composed, topic, concept)
            self._face_data = {}            # no face detector here — safe default
            composed = self._apply_focus_blur(composed, concept)

            _emotion = getattr(concept, "emotion", "neutral")
            if _emotion in ("fear", "urgency"):
                composed = self._render_text_with_stroke(composed, concept)
            elif _emotion in ("curiosity", "hope"):
                composed = self._render_modern_text(composed, concept)
            else:
                composed = self._render_text_with_stroke(composed, concept)

            import random as _random
            _rng = _random.Random(getattr(concept, "seed", 0))
            if _rng.random() < 0.3:
                composed = self._render_attention_anchor(composed, concept)
            if _rng.random() < 0.3:
                composed = self._render_accent_bar(composed, concept)

            composed = self._apply_vignette(composed, concept)

            # ── 4. Save output ────────────────────────────────────────────────
            _slug = _re.sub(r"[^\\w]", "_", getattr(concept, "main_text", topic))[:30]
            _seed_val = getattr(concept, "seed", 0)
            _filename = f"{_slug}_{_seed_val % 9999:04d}_v{getattr(concept, 'variation_index', 0)}.jpg"
            _out_path = self.output_dir / _filename

            _ok = cv2.imwrite(
                str(_out_path),
                composed,
                [cv2.IMWRITE_JPEG_QUALITY, self.JPEG_QUALITY],
            )

            if not _ok:
                logger.error("compose_thumbnail: imwrite failed → %s", _out_path)
                return None, {"generation_time_ms": 0.0}

            _elapsed_ms = (_time.perf_counter() - _t0) * 1000
            logger.info(
                "compose_thumbnail: ✅ %s (%.0f ms) | provider=%s emotion=%s",
                _filename, _elapsed_ms, image_provider, _emotion,
            )
            return str(_out_path), {"generation_time_ms": _elapsed_ms}

        except Exception as _exc:
            logger.error("compose_thumbnail: pipeline failed — %s", _exc)
            return None, {"generation_time_ms": 0.0}

'''

thumbnail_patches = [
    (
        "BUG1-compose_thumbnail",

        # Target: the separator comment + class ProfessionalThumbnailEngine line
        "# ============================================================================\n"
        "# PIPELINE ORCHESTRATOR — PROFESSIONAL THUMBNAIL ENGINE\n"
        "# ============================================================================\n"
        "\n"
        "class ProfessionalThumbnailEngine:\n",

        # Replacement: insert the method BEFORE the separator
        COMPOSE_METHOD
        + "# ============================================================================\n"
        "# PIPELINE ORCHESTRATOR — PROFESSIONAL THUMBNAIL ENGINE\n"
        "# ============================================================================\n"
        "\n"
        "class ProfessionalThumbnailEngine:\n",

        "add missing compose_thumbnail() to ProfessionalThumbnailComposer",
    ),
]

# ---------------------------------------------------------------------------
# BUG 2 — Unicode-safe exception handler in intelligent_orchestrator.py
# ---------------------------------------------------------------------------

orchestrator_patches = [
    (
        "BUG2-unicode-safe-handler",

        "        except Exception as e:\n"
        "            logger.error(f\"💥 Pipeline execution failed: {e}\")\n"
        "            import traceback\n"
        "            traceback.print_exc()\n"
        "            return await self._handle_enhanced_pipeline_failure(e, pipeline_state, topic, max_retries)\n",

        "        except Exception as e:\n"
        "            logger.error(f\"💥 Pipeline execution failed: {e}\")\n"
        "            try:\n"
        "                import traceback as _tb\n"
        "                _tb.print_exc()\n"
        "            except UnicodeDecodeError:\n"
        "                # Python's traceback formatter can crash on incomplete UTF-8\n"
        "                # sequences in source lines — log a safe fallback instead.\n"
        "                logger.error(\"(traceback unavailable — UnicodeDecodeError in formatter)\")\n"
        "                logger.error(\"Exception type: %s\", type(e).__name__)\n"
        "            return await self._handle_enhanced_pipeline_failure(e, pipeline_state, topic, max_retries)\n",

        "wrap traceback.print_exc() in UnicodeDecodeError guard in top-level pipeline handler",
    ),

    # Also guard the two traceback.print_exc() calls inside _guaranteed_thumbnail_generation
    (
        "BUG2-unicode-safe-thumbnail-import",

        "        except ImportError as e:\n"
        "            logger.error(f\"❌ Import error: {e}\")\n"
        "            import traceback\n"
        "            traceback.print_exc()\n"
        "        except Exception as e:\n"
        "            logger.error(f\"💥 Professional thumbnail generation failed: {e}\")\n"
        "            import traceback\n"
        "            traceback.print_exc()\n",

        "        except ImportError as e:\n"
        "            logger.error(f\"❌ Import error: {e}\")\n"
        "            try:\n"
        "                import traceback as _tb; _tb.print_exc()\n"
        "            except UnicodeDecodeError:\n"
        "                logger.error(\"(traceback unavailable — UnicodeDecodeError in formatter)\")\n"
        "        except Exception as e:\n"
        "            logger.error(f\"💥 Professional thumbnail generation failed: {e}\")\n"
        "            try:\n"
        "                import traceback as _tb; _tb.print_exc()\n"
        "            except UnicodeDecodeError:\n"
        "                logger.error(\"(traceback unavailable — UnicodeDecodeError in formatter)\")\n"
        "                logger.error(\"Exception type: %s | args: %s\", type(e).__name__, str(e)[:200])\n",

        "guard traceback.print_exc() in _guaranteed_thumbnail_generation exception handlers",
    ),
]

# ---------------------------------------------------------------------------
# Run patches
# ---------------------------------------------------------------------------

HERE = Path(__file__).parent

patch_file(HERE / "professional_thumbnail_engine.py", thumbnail_patches)
patch_file(HERE / "intelligent_orchestrator.py",      orchestrator_patches)

applied = sum(1 for r in results if r[1])
print(f"\n{'='*60}")
print(f"Patch summary: {applied}/{len(results)} fixes applied")
print(f"{'='*60}")
for fix_id, success, detail in results:
    icon = "\u2705" if success else "\u26a0\ufe0f "
    print(f"  {icon} [{fix_id}] {detail}")

sys.exit(0 if applied == len(results) else 1)