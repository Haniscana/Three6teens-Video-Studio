import asyncio
import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class MockScriptGenerator:
    def __init__(self, config): pass
    async def generate_script(self, topic, style, duration, modify_script=None):
        logger.info(f"✍️ Generating mock script for '{topic}'...")
        script = (f"Hello and welcome to today's video on '{topic}'. "
                  f"This script is {style} style and approx {duration:.1f}s. "
                  f"{modify_script if modify_script else ''}")
        await asyncio.sleep(0.2)
        return script


class MockTTSEngine:
    def __init__(self, config): pass
    async def generate_speech(self, text, output_path, voice):
        words = len(text.split())
        duration = round(5.0 + (words * 0.15), 2)
        logger.info(f"🎙️ Generating mock TTS audio ({duration:.2f}s)...")
        Path(output_path).touch()
        await asyncio.sleep(0.1)
        return duration


class MockSubtitleEngine:
    def __init__(self, config): pass
    async def generate_srt_from_audio(self, audio_path, srt_path, audio_duration):
        logger.info(f"💬 Generating mock SRT for {audio_duration:.2f}s...")
        srt_content = f"""1
00:00:00,000 --> 00:00:05,000
Welcome.

2
00:00:05,000 --> 00:00:{int(audio_duration)},000
Enjoy!
"""
        Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
        Path(srt_path).write_text(srt_content, encoding='utf-8')
        await asyncio.sleep(0.1)
        return {"file_path": str(srt_path), "segments": 2}


class MockMusicMixer:
    def __init__(self, config): pass
    async def mix_audio(self, original_audio_path, mixed_audio_path):
        logger.info("🎶 Mock mixing background music.")
        try:
            shutil.copy(original_audio_path, mixed_audio_path)
        except Exception:
            Path(mixed_audio_path).touch()
        return mixed_audio_path


class MockSceneGenerator:
    def __init__(self, config): pass
    async def generate_scene(self, topic, output_path, duration):
        logger.info(f"🎬 Generating dynamic scene '{topic}' ({duration}s)...")
        Path(output_path).touch()
        await asyncio.sleep(0.1)
        return output_path


class MockUploader:
    def __init__(self, config): pass
    async def upload_video(self, video_path, topic):
        logger.info(f"📤 Mock uploading video '{video_path}' for '{topic}'")
        await asyncio.sleep(0.2)
        return {"status": "success", "url": f"https://mocktube.com/{hash(topic)}"}
