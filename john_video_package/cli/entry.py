# john_video_package/cli/entry.py

import sys
import asyncio
import logging
import argparse

from john_video_package.core.config import load_config
from john_video_package.services.pipeline.intelligent_orchestrator import IntelligentVideoOrchestrator

logger = logging.getLogger(__name__)


# -------------------------
# Logging Setup
# -------------------------
def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
        ],
    )


# -------------------------
# Voice Normalization
# -------------------------
def normalize_voice(user_voice: str) -> str:
    valid_voices = ["Christopher", "Jennifer", "Matthew", "Amy", "Joanna"]

    voice_map = {
        "en": "Christopher",  # ✅ male default
    }

    voice = user_voice

    # Map language → voice
    if voice in voice_map:
        voice = voice_map[voice]

    # Validate
    if voice not in valid_voices:
        print(f"⚠️ Invalid voice '{user_voice}', defaulting to Christopher")
        voice = "Christopher"

    return voice


# -------------------------
# Main Async Logic
# -------------------------
async def main_async():
    try:
        setup_logging()
        logger.info("🚀 Starting John Video Pipeline")

        # CLI args
        parser = argparse.ArgumentParser(
            description="John Video - Professional Video Creator"
        )

        parser.add_argument("--topic", required=True, help="Video topic")
        parser.add_argument("--voice", default="en", help="Voice (default: en)")
        parser.add_argument("--style", default="educational", help="Video style")
        parser.add_argument("--modify-script", help="Path to existing script file")
        parser.add_argument("--output", help="Output file path")

        args = parser.parse_args()

        # Normalize voice
        voice = normalize_voice(args.voice)

        # Load config
        config = load_config()

        # Initialize orchestrator
        orchestrator = IntelligentVideoOrchestrator(config)

        print("STEP 1: About to call orchestrator")

        # Run pipeline
        result = await orchestrator.create_complete_video(
            topic=args.topic,
            voice=voice,
            style=args.style,
            modify_script=args.modify_script,
        )

        print("STEP 2: Orchestrator returned")
        print("RESULT:", result)

        # Handle result
        if result.get("success"):
            logger.info("🎉 Video creation completed successfully!")

            if "video" in result:
                logger.info(f"📹 Video file: {result['video']['file_path']}")

        else:
            logger.error(f"❌ Video creation failed: {result.get('error', 'Unknown error')}")
            sys.exit(1)

    except Exception:
        import traceback

        logger.error("💥 Fatal error occurred:")
        traceback.print_exc()
        sys.exit(1)

    finally:
        if "orchestrator" in locals():
            orchestrator.close()


# -------------------------
# Entry Point
# -------------------------
def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()