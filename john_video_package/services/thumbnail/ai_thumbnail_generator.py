import os
import math
import re
from datetime import datetime

try:
    from PIL import Image, ImageDraw, ImageFilter
    _PIL_OK = True
except ImportError:
    _PIL_OK = False

# ── PATCH: Domain-aware colour palette for themed gradient backgrounds ────────
_DOMAIN_PALETTE = {
    "health":       {"top": (80, 10, 10),   "bot": (20, 0, 40),   "accent": (200, 40, 40)},
    "medical":      {"top": (10, 40, 80),   "bot": (5, 10, 30),   "accent": (40, 140, 220)},
    "finance":      {"top": (10, 40, 10),   "bot": (5, 20, 5),    "accent": (30, 180, 80)},
    "technology":   {"top": (5, 10, 40),    "bot": (0, 5, 20),    "accent": (60, 100, 255)},
    "tech":         {"top": (5, 10, 40),    "bot": (0, 5, 20),    "accent": (60, 100, 255)},
    "ai":           {"top": (10, 5, 50),    "bot": (0, 0, 25),    "accent": (120, 60, 255)},
    "history":      {"top": (50, 35, 10),   "bot": (20, 12, 5),   "accent": (180, 130, 50)},
    "education":    {"top": (10, 20, 60),   "bot": (5, 10, 30),   "accent": (80, 140, 220)},
    "spirituality": {"top": (70, 45, 10),   "bot": (35, 18, 5),   "accent": (240, 190, 70)},
    "theology":     {"top": (40, 25, 10),   "bot": (15, 8, 3),    "accent": (200, 150, 50)},
    "motivation":   {"top": (60, 25, 0),    "bot": (20, 8, 0),    "accent": (255, 120, 0)},
    "crime":        {"top": (20, 5, 5),     "bot": (5, 0, 0),     "accent": (180, 20, 20)},
    "documentary":  {"top": (15, 15, 15),   "bot": (5, 5, 5),     "accent": (160, 160, 160)},
    "general":      {"top": (15, 15, 30),   "bot": (5, 5, 15),    "accent": (80, 80, 200)},
}
# ── END PATCH ─────────────────────────────────────────────────────────────────


class AIThumbnailGenerator:
    """
    Lightweight AI fallback (NO heavy models).
    Creates domain-themed gradient thumbnails with text — NEVER returns black.
    """

    def __init__(self, output_dir="temp_ai_thumbnails", workspace=None):
        self.output_dir = (
            str(workspace.get_thumbnail_dir())
            if workspace
            else output_dir
        )
        os.makedirs(self.output_dir, exist_ok=True)

    @staticmethod
    def _safe_filename(text: str) -> str:
        """
        Convert arbitrary topic text to a safe cross-platform filename stem.
        Removes invalid filesystem chars, normalises whitespace, caps length.
        """
        import unicodedata
        # Normalise unicode (NFC) then strip non-ASCII safely
        text = unicodedata.normalize("NFC", text)
        # Remove characters invalid on Windows/Linux/macOS filesystems
        text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', text)
        # Remove emoji and other non-printable symbols (keep letters/digits/spaces/hyphens)
        text = re.sub(r'[^\w\s\-]', ' ', text, flags=re.UNICODE)
        # Lower-case, collapse whitespace, replace spaces with underscore
        text = text.lower().strip()
        text = re.sub(r'[\s_]+', '_', text)
        text = text.strip('_')
        # Cap length and prevent empty result
        text = text[:80] or "thumbnail"
        return text

    def generate(self, topic: str, caption: str, domain: str = "general", draw_text: bool = True) -> str:
        """Generate a themed thumbnail. Always returns a path (never None)."""
        try:
            import uuid as _uuid
            safe_topic = self._safe_filename(topic)
            _uid = _uuid.uuid4().hex[:6]
            filename = f"{safe_topic}_{int(datetime.now().timestamp())}_{_uid}.png"
            path = os.path.join(self.output_dir, filename)

            if _PIL_OK:
                img = self._themed_gradient(topic, caption, domain, draw_text)
            else:
                # Absolute last resort — write a 1-pixel valid PNG via raw bytes
                img = self._minimal_pil_image()

            img.save(path)
            return path

        except Exception as e:
            print("AI Thumbnail generation failed:", e)
            # ── PATCH: absolute failsafe — write raw valid JPEG bytes ─────────
            return self._write_emergency_image(topic)

    # ── PATCH: Themed gradient generator ──────────────────────────────────────
    def _themed_gradient(self, topic: str, caption: str, domain: str, draw_text: bool = True) -> "Image.Image":
        """
        Build a 1280×720 gradient thumbnail themed by domain.
        Includes: vertical gradient, radial glow, accent line, and caption text.
        """
        W, H = 1280, 720
        palette = _DOMAIN_PALETTE.get(domain, _DOMAIN_PALETTE["general"])
        top_c   = palette["top"]
        bot_c   = palette["bot"]
        accent  = palette["accent"]

        # ── Vertical gradient background ──────────────────────────────────────
        img  = Image.new("RGB", (W, H))
        draw = ImageDraw.Draw(img)

        for y in range(H):
            t = y / H
            r = int(top_c[0] + (bot_c[0] - top_c[0]) * t)
            g = int(top_c[1] + (bot_c[1] - top_c[1]) * t)
            b = int(top_c[2] + (bot_c[2] - top_c[2]) * t)
            draw.line([(0, y), (W, y)], fill=(r, g, b))

        # ── Radial glow at centre ──────────────────────────────────────────────
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        gd   = ImageDraw.Draw(glow)
        cx, cy = W // 2, H // 2
        for radius in range(min(cx, cy), 0, -4):
            t = 1.0 - radius / min(cx, cy)
            r = int(accent[0] * t * 0.55)
            g = int(accent[1] * t * 0.55)
            b = int(accent[2] * t * 0.55)
            gd.ellipse(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                fill=(r, g, b),
            )
        img = Image.blend(img, glow, alpha=0.72)
        draw = ImageDraw.Draw(img)

        # ── Accent bar (bottom strip) ──────────────────────────────────────────
        bar_h = 8
        for x in range(W):
            t = x / W
            r = int(accent[0] * (0.4 + 0.6 * t))
            g = int(accent[1] * (0.4 + 0.6 * t))
            b = int(accent[2] * (0.4 + 0.6 * t))
            draw.line([(x, H - bar_h), (x, H)], fill=(r, g, b))

        # ── Caption text ───────────────────────────────────────────────────────
            # REPLACE 3/3
        if not draw_text:
            return img
        caption_safe = caption.upper()[:60] if caption else topic.upper()[:60]
        font = self._load_font(72)
        font_small = self._load_font(36)

        # Shadow
        for dx, dy in [(-3, 3), (3, 3), (0, 4)]:
            draw.text((80 + dx, 260 + dy), caption_safe, font=font, fill=(0, 0, 0))
        draw.text((80, 260), caption_safe, font=font, fill=(255, 255, 255))

        # Topic sub-label
        draw.text((82, 370), topic[:80], font=font_small, fill=(200, 200, 200))

        return img

    @staticmethod
    def _load_font(size: int):
        """Load best available bold font, fall back to default."""
        _FONT_PATHS = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
        try:
            from PIL import ImageFont
            for fp in _FONT_PATHS:
                if os.path.exists(fp):
                    return ImageFont.truetype(fp, size)
            return ImageFont.load_default()
        except Exception:
            try:
                from PIL import ImageFont
                return ImageFont.load_default()
            except Exception:
                return None

    @staticmethod
    def _minimal_pil_image() -> "Image.Image":
        """Dark-blue 1280×720 image — never black."""
        return Image.new("RGB", (1280, 720), (10, 15, 40))

    def _write_emergency_image(self, topic: str) -> str:
        """
        Last-resort: write a minimal valid JPEG without depending on anything.
        Uses only stdlib. Returns path or empty string.
        """
        try:
            import struct, zlib
            # Create a tiny 1×1 dark-blue PNG (valid file, non-black)
            # Then use PIL to expand it if available
            emergency_dir = self.output_dir
            os.makedirs(emergency_dir, exist_ok=True)
            fname = f"emergency_{int(datetime.now().timestamp())}.png"
            path  = os.path.join(emergency_dir, fname)

            if _PIL_OK:
                img = Image.new("RGB", (1280, 720), (10, 15, 40))
                draw = ImageDraw.Draw(img)
                draw.text((80, 300), topic[:60].upper(), fill=(200, 200, 200))
                img.save(path)
                return path

            # Raw minimal 1×1 blue PNG (7-byte RGB pixel: 0x0A 0x0F 0x28)
            def _png_chunk(name: bytes, data: bytes) -> bytes:
                crc = zlib.crc32(name + data) & 0xFFFFFFFF
                return struct.pack(">I", len(data)) + name + data + struct.pack(">I", crc)

            ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
            raw_row = b"\x00\x0A\x0F\x28"  # filter=None, R=10, G=15, B=40
            idat = zlib.compress(raw_row)
            png = b"\x89PNG\r\n\x1a\n"
            png += _png_chunk(b"IHDR", ihdr)
            png += _png_chunk(b"IDAT", idat)
            png += _png_chunk(b"IEND", b"")
            with open(path, "wb") as f:
                f.write(png)
            return path
        except Exception as final_exc:
            print("Emergency image write failed:", final_exc)
            return ""
    # ── END PATCH ─────────────────────────────────────────────────────────────