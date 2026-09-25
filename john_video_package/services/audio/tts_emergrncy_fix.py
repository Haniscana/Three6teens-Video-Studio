# tts_emergency_fix.py
import asyncio
import os
import time
from john_video_package.services.audio.tts_engine import ProfessionalTTSEngine
from john_video_package.core.models import VideoConfig

async def emergency_tts_fix():
    """Emergency TTS fix with timeout and fallbacks"""
    print("🚨 Implementing TTS emergency fix...")

    config = VideoConfig()
    tts_engine = ProfessionalTTSEngine(config)

    # Read the script
    with open("scripts/cardiac_symptoms_quick.txt", "r") as f:
        script = f.read()

    output_path = "emergency_audio.wav"

    # Try TTS with timeout
    try:
        print("🔄 Attempting TTS with 30-second timeout...")
        tts_task = asyncio.create_task(
            tts_engine.generate_speech(script, output_path, "Christopher")
        )

        # Wait with timeout
        await asyncio.wait_for(tts_task, timeout=30.0)
        print("✅ TTS completed successfully!")

    except asyncio.TimeoutError:
        print("❌ TTS timed out - using fallback audio")
        # Create silent audio as fallback
        os.system(f'ffmpeg -f lavfi -i anullsrc=r=44100:cl=stereo -t 60 {output_path}')

    except Exception as e:
        print(f"❌ TTS failed: {e}")
        # Create silent audio as fallback
        os.system(f'ffmpeg -f lavfi -i anullsrc=r=44100:cl=stereo -t 60 {output_path}')

    print(f"🎵 Audio ready: {output_path}")

if __name__ == "__main__":
    asyncio.run(emergency_tts_fix())