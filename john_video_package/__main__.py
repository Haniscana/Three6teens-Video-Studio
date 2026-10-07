#!/usr/bin/env python
"""Main entry point for john_video_package"""

import sys
from pathlib import Path

# Add project root to path ONCE at the very beginning
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Now your regular imports
import asyncio
import argparse
import logging
import os

from john_video_package.config.app_paths import projects_root
from john_video_package.config.token_config import list_available_accounts

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    parser = argparse.ArgumentParser(description="Three6teens Video Maker - Script Only")

    # Resume flags — mutually exclusive with --topic requirement
    parser.add_argument("--resume", action="store_true", help="Resume from last checkpoint")
    parser.add_argument("--continue", dest="resume", action="store_true", help="Resume from last checkpoint")

    parser.add_argument("--topic", default=None, help="Video topic")
    parser.add_argument("--voice", default="Christopher", help="TTS voice")
    parser.add_argument("--style", default="educational", help="Content style (any value accepted)")

    parser.add_argument('--duration', type=str, default='5 min',
                        help='Video duration: "1 min", "3 min", "5 min", "10 min", "15 min", "100 min"')

    # Enhanced script arguments
    parser.add_argument('--audience', type=str, default='general',
                        help='Target audience — adjusts language complexity')

    # Removed choices restriction - now accepts ANY tone string
    parser.add_argument('--tone', type=str, default='general_informative',
                        help='Script tone. Examples: medical_serious, empathetic_medical, spiritual_inspirational, '
                             'storytelling, urgent_medical, youth_friendly, preventive_focus, general_informative, '
                             'or ANY custom description like "warm and caring"')

    parser.add_argument('--outline', type=str, default='',
                        help='Optional bullet points to guide the script structure')

    # Script file handling
    parser.add_argument("--modify-script", help="Use exact script file (bypasses AI)")
    parser.add_argument("--script-file", help="Use specific script file")

    #youtube uploads
    parser.add_argument("--account", default="default",
                        help="YouTube account to upload to: default, channel2, channel3")

    # Video settings
    parser.add_argument("--upload", action="store_true", help="Upload to platforms")
    parser.add_argument("--music", action="store_true", default=True, help="Add background music")
    parser.add_argument("--quality", default="balanced", choices=["fast", "balanced", "high_quality"],
                        help="Video quality preset")
    parser.add_argument("--scene-style", default="dynamic_medical", help="Scene generation style")
    parser.add_argument("--max-retries", type=int, default=3, help="Maximum retry attempts")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in minutes")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Preview selected media before rendering"
    )
    parser.add_argument("--title", type=str, default="", help="Own video title (optional)")

    args = parser.parse_args()
    logger.info(f" CLI account={args.account}")

    # Safe upload account gate using the GUI picker.
    def _run_account_picker_gui(known_accounts: list) -> str:
        """
        Open a small tkinter window.
        Returns chosen account name, or '__add_new__' if user wants OAuth,
        or '' if cancelled.
        """
        try:
            import tkinter as tk
            from tkinter import simpledialog, messagebox
        except ImportError:
            return ""  # tkinter unavailable — fall through to terminal prompt

        result = {"choice": ""}

        root = tk.Tk()
        root.title("Select YouTube Account")
        root.resizable(False, False)
        root.attributes("-topmost", True)

        # ── Header ────────────────────────────────────────────────────────────
        tk.Label(
            root,
            text="  Select Upload Account",
            font=("Segoe UI", 13, "bold"),
            pady=10, padx=20
        ).pack()

        tk.Label(
            root,
            text="Choose an existing channel or add a new one:",
            font=("Segoe UI", 9),
            fg="#555555",
            pady=2, padx=20
        ).pack()

        tk.Frame(root, height=1, bg="#dddddd").pack(fill="x", padx=15, pady=6)

        # ── Existing channel buttons ───────────────────────────────────────────
        if known_accounts:
            tk.Label(
                root,
                text="Existing channels:",
                font=("Segoe UI", 9, "bold"),
                anchor="w", padx=20
            ).pack(fill="x")

            for _acct in known_accounts:
                def _make_cb(name=_acct):
                    def _cb():
                        result["choice"] = name
                        root.destroy()

                    return _cb

                tk.Button(
                    root,
                    text=f"  ▶  {_acct}",
                    font=("Segoe UI", 10),
                    anchor="w",
                    relief="flat",
                    bg="#f0f4ff",
                    activebackground="#d0dcff",
                    padx=20, pady=6,
                    cursor="hand2",
                    command=_make_cb(_acct)
                ).pack(fill="x", padx=15, pady=2)
        else:
            tk.Label(
                root,
                text="No existing channels found.",
                font=("Segoe UI", 9),
                fg="#888888",
                pady=4, padx=20
            ).pack()

        tk.Frame(root, height=1, bg="#dddddd").pack(fill="x", padx=15, pady=8)

        # ── Add New Account ────────────────────────────────────────────────────
        def _add_new():
            _name = simpledialog.askstring(
                "New Account",
                "Enter a short name for this channel\n(e.g. easy_medics, farmers254):",
                parent=root
            )
            if _name and _name.strip():
                result["choice"] = _name.strip().replace(" ", "_")
                root.destroy()

        tk.Button(
            root,
            text="    Add New Account (OAuth login)",
            font=("Segoe UI", 10),
            anchor="w",
            relief="flat",
            bg="#e8f5e9",
            activebackground="#c8e6c9",
            padx=20, pady=6,
            cursor="hand2",
            command=_add_new
        ).pack(fill="x", padx=15, pady=2)

        # ── Cancel ─────────────────────────────────────────────────────────────
        tk.Button(
            root,
            text="    Cancel",
            font=("Segoe UI", 9),
            anchor="w",
            relief="flat",
            fg="#888888",
            padx=20, pady=4,
            cursor="hand2",
            command=root.destroy
        ).pack(fill="x", padx=15, pady=(6, 14))

        # Centre on screen
        root.update_idletasks()
        _w = root.winfo_reqwidth()
        _h = root.winfo_reqheight()
        _sw = root.winfo_screenwidth()
        _sh = root.winfo_screenheight()
        root.geometry(f"+{(_sw - _w) // 2}+{(_sh - _h) // 2}")

        root.mainloop()
        return result["choice"]

    def _terminal_account_picker(known_accounts: list) -> str:
        """Fallback plain-text picker when tkinter is unavailable."""
        print("\n" + "=" * 55)
        print("  YouTube Upload — Select Account")
        print("=" * 55)
        if known_accounts:
            print("\nExisting channels:")
            for _i, _a in enumerate(known_accounts, 1):
                print(f"  [{_i}] {_a}")
            print(f"  [{len(known_accounts) + 1}] Add new account (OAuth login)")
            print("  [0] Cancel / skip upload")
            print()
            _raw = input("Enter number: ").strip()
            try:
                _n = int(_raw)
                if _n == 0:
                    return ""
                if 1 <= _n <= len(known_accounts):
                    return known_accounts[_n - 1]
                if _n == len(known_accounts) + 1:
                    _name = input("Short name for new channel (e.g. easy_medics): ").strip()
                    return _name.replace(" ", "_") if _name else ""
            except ValueError:
                pass
        else:
            print("\nNo existing channels found.")
            print("  [1] Add new account (OAuth login)")
            print("  [0] Cancel / skip upload")
            _raw = input("Enter number: ").strip()
            if _raw == "1":
                _name = input("Short name for new channel: ").strip()
                return _name.replace(" ", "_") if _name else ""
        return ""

    # Only gate when --upload is active AND user did not explicitly name an account
    if (
        getattr(args, "upload", False)
        and getattr(args, "account", "default") == "default"
        and os.getenv("JOHN_VIDEO_NO_PROMPT") == "1"
    ):
        logger.error(
            "Upload requires an explicit account when interactive prompts are disabled."
        )
        sys.exit(1)
    if getattr(args, "upload", False) and getattr(args, "account", "default") == "default":
        _accounts = list_available_accounts()

        # Try GUI first; fall back to terminal prompt
        _chosen = _run_account_picker_gui(_accounts)
        if not _chosen:
            _chosen = _terminal_account_picker(_accounts)

        if not _chosen:
            print("\n[UPLOAD CANCELLED] No account selected. Exiting.")
            sys.exit(0)

        args.account = _chosen
        logger.info(f" Account selected via picker: {args.account}")
    # Resume mode: find latest checkpoint folder
    if args.resume:
        import json as _json
        _pkg_root = Path(__file__).parent.parent
        _projects_root = projects_root(_pkg_root / "projects")
        _checkpoint_data = None
        _resume_folder = None
        if _projects_root.exists():
            _TERMINAL_STAGES = {"platform_upload", "quality_assurance", "results_compilation"}
            _all_cp = sorted(
                [p for p in _projects_root.iterdir() if (p / "pipeline_checkpoint.json").exists()],
                key=lambda p: p.stat().st_mtime, reverse=True
            )
            # Pick the most recent checkpoint that belongs to an INCOMPLETE render
            # (i.e. not fully finished — last stage is not a terminal stage)
            for _cp_candidate in _all_cp:
                try:
                    _cp_raw = _json.loads((_cp_candidate / "pipeline_checkpoint.json").read_text(encoding="utf-8"))
                    _last_stage = _cp_raw.get("last_completed_stage", "")
                    # Accept incomplete renders only — skip fully finished ones
                    # (terminal = upload done or quality passed)
                    if _last_stage not in _TERMINAL_STAGES:
                        _resume_folder = str(_cp_candidate)
                        _checkpoint_data = _cp_raw
                        break
                except Exception:
                    continue
            # If all are terminal (all completed), fall back to the most recent one
            if not _checkpoint_data and _all_cp:
                _resume_folder = str(_all_cp[0])
                _checkpoint_data = _json.loads((_all_cp[0] / "pipeline_checkpoint.json").read_text(encoding="utf-8"))
        if not _checkpoint_data:
            print("No resumable checkpoint found.\nStart a new render first.")
            sys.exit(0)

        # Legacy checkpoint detection (missing project/config blocks)
        _cp_project = _checkpoint_data.get("project", {})
        _cp_config = _checkpoint_data.get("config", {})
        if not _cp_project and not _cp_config:
            _cp_project = {
                "topic": _checkpoint_data.get("topic"),
                "output_dir": _checkpoint_data.get("project_folder"),
                "project_id": _checkpoint_data.get("project_id"),
            }
            _cp_config = {}
            if not _cp_project.get("topic") or not _cp_project.get("output_dir"):
                print(
                    "[RESUME] Legacy checkpoint detected.\n"
                    "Resume metadata incomplete.\n"
                    "Please restart with original parameters."
                )
                sys.exit(1)
            logger.warning(
                "[RESUME] Legacy checkpoint detected — config fields unavailable. Using CLI args for config.")

        # Validate output_dir exists
        _output_dir = _cp_project.get("output_dir") or _checkpoint_data.get("project_folder")
        if not _output_dir or not Path(_output_dir).exists():
            logger.error("[RESUME] Invalid checkpoint. Missing assets: ['output_dir (%s)']", _output_dir)
            print(f"[ERROR]\nInvalid checkpoint.\nMissing assets: [output_dir ({_output_dir})]")
            sys.exit(1)

        # Warn on conflicting CLI args
        _RESUME_DEFAULTS = {"topic": None, "duration": "5 min", "tone": "general_informative",
                            "audience": "general", "voice": "Christopher", "outline": "", "style": "educational"}
        _conflicting = [k for k, v in _RESUME_DEFAULTS.items() if getattr(args, k, v) != v]
        if _conflicting:
            logger.warning("[RESUME] Ignoring CLI args during resume: %s", ", ".join(_conflicting))

        # Restore project identity — checkpoint is source of truth
        _restored_topic = _cp_project.get("topic") or _checkpoint_data.get("topic")
        if not _restored_topic:
            print("[RESUME ERROR] Checkpoint has no topic — cannot resume. Please restart.")
            sys.exit(1)
        args.topic = _restored_topic
        args.duration = _cp_config.get("duration") or args.duration
        args.tone = _cp_config.get("tone") or args.tone
        args.audience = _cp_config.get("audience") or args.audience
        args.voice = _cp_config.get("voice") or args.voice
        args.outline = _cp_config.get("outline") if _cp_config.get("outline") is not None else args.outline
        args.style = _cp_config.get("style") or args.style
        args._resume_folder = _resume_folder

        print(f"[CHECKPOINT] found")
        print(f"[CHECKPOINT] resuming from stage={_checkpoint_data.get('last_completed_stage')}")
        print(
            f"[RESUME] Restored project:\n  Topic:  {args.topic}\n  Stage:  {_checkpoint_data.get('last_completed_stage')}\n  Output: {_output_dir}")
    else:
        args._resume_folder = None
        if not args.topic:
            parser.error("the following arguments are required: --topic")

    # Create configuration
    try:
        from john_video_package.core.models import VideoConfig
        config = VideoConfig()
        config.project_folder = projects_root(Path(__file__).parent.parent / "projects")
    except ImportError as e:
        logger.error(f" Could not import VideoConfig: {e}")

        # Create a simple config object as fallback
        class SimpleConfig:
            pass

        config = SimpleConfig()
        config.project_folder = projects_root(Path(__file__).parent.parent / "projects")

    # SIMPLE IMPORT - try direct import first
    try:
        from john_video_package.services.pipeline.intelligent_orchestrator import EnhancedSimplifiedVideoOrchestrator
        orchestrator = EnhancedSimplifiedVideoOrchestrator(
            config,
            account=args.account
        )
        logger.info(" Using EnhancedSimplifiedVideoOrchestrator")
    except ImportError as e:
        logger.warning(f" Enhanced import failed: {e}, trying alternatives...")
        try:
            from john_video_package.services.pipeline.intelligent_orchestrator import IntelligentVideoOrchestrator
            orchestrator = IntelligentVideoOrchestrator(
                config,
                account=args.account
            )
            logger.info(" Using IntelligentVideoOrchestrator")
        except ImportError as e2:
            logger.error(f" No orchestrator class found: {e2}")
            logger.error(
                "Make sure the orchestrator file exists at: john_video_package/services/pipeline/intelligent_orchestrator/")
            sys.exit(1)

    # Wire resume folder into orchestrator before pipeline starts
    if args._resume_folder:
        orchestrator._resume_project_folder = args._resume_folder

    try:
        # Map modify_script to script_file for backward compatibility
        script_file = args.script_file or args.modify_script

        logger.info(f" Starting video pipeline for: {args.topic}")
        logger.info(f"⏱ Duration: {args.duration}")
        logger.info(f" Tone: {args.tone}")
        logger.info(f" Audience: {args.audience}")


        if script_file:
            _p = Path(script_file).expanduser()
            _pkg_dir = Path(__file__).resolve().parent
            _proj_dir = _pkg_dir.parent
            if _p.is_absolute():
                _candidates = [_p]
            else:
                _candidates = [
                    Path.cwd() / _p,
                    Path.cwd() / "scripts" / _p.name,
                    _proj_dir / _p,
                    _proj_dir / "scripts" / _p.name,
                    _pkg_dir / _p,
                ]
            script_path = next((c for c in _candidates if c.is_file()), None)
            if script_path is None:
                logger.error(f" Script file not found: {script_file} (cwd={Path.cwd()})")
                for c in _candidates:
                    logger.error(f"   tried: {c}")
                sys.exit(1)
            script_file = str(script_path)
            logger.info(f" Using script file: {script_file}")
            logger.info(
                f" Script content preview: {script_path.read_text(encoding='utf-8', errors='replace')[:100]}...")

        # Pass parameters correctly
        result = await orchestrator.create_complete_video(
            topic=args.topic,
            voice=args.voice,
            style=args.style,
            duration=args.duration,
            script_file=script_file,
            modify_script=args.modify_script,
            upload=args.upload,
            background_music=args.music,
            quality_preset=args.quality,
            scene_style=args.scene_style,
            max_retries=args.max_retries,
            timeout_minutes=args.timeout,
            audience=args.audience,
            tone=args.tone,
            outline=args.outline,
            own_title=args.title
        )

        if result.get("success"):
            logger.info(" Video created successfully!")

            # Handle different result formats
            if 'project' in result:
                logger.info(f" Project: {result['project']['project_folder']}")
            if 'video' in result and result['video']:
                video_data = result['video']
                if isinstance(video_data, dict):
                    logger.info(f" Video: {video_data.get('file_path', 'N/A')}")
                    if 'duration_seconds' in video_data:
                        logger.info(f"⏱ Duration: {video_data['duration_seconds']:.1f}s")
            if 'quality_report' in result:
                logger.info(f" Quality Score: {result['quality_report'].get('quality_score', 0):.1f}%")
            if 'performance' in result:
                logger.info(f" Processing time: {result['performance'].get('total_time_seconds', 0):.1f}s")

            # Show quality report if there were issues
            if 'quality_report' in result and not result['quality_report'].get('overall_pass', True):
                logger.warning(" Quality issues detected:")
                for issue in result['quality_report'].get('issues', []):
                    logger.warning(f"   - {issue}")
        else:
            logger.error(f" Pipeline failed: {result.get('error', 'Unknown error')}")
            sys.exit(1)

    except Exception as e:
        logger.error(f" Pipeline crashed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        if hasattr(orchestrator, 'close'):
            orchestrator.close()


if __name__ == "__main__":
    asyncio.run(main())