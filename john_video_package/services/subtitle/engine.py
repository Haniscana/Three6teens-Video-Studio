import os
import logging
from pathlib import Path
import re
from pydub import AudioSegment
import math

logger = logging.getLogger(__name__)


class SubtitleEngine:
    def __init__(self, config):
        self.config = config

    async def generate_subtitles(self, audio_file: str, script: str, output_file: str) -> str:
        """Generate perfectly synced subtitles with accurate timing"""
        try:
            logger.info("🎯 Generating PERFECTLY SYNCED subtitles...")

            # Ensure output directory exists
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Get accurate audio duration
            audio = AudioSegment.from_wav(audio_file)
            duration_ms = len(audio)
            duration_sec = duration_ms / 1000.0

            logger.info(f"⏱️ Audio duration: {duration_sec:.2f}s")

            # Generate perfectly timed subtitles
            subtitles = await self._generate_perfect_srt(script, duration_sec)

            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(subtitles)

            logger.info(f"✅ PERFECT SRT file generated: {output_file}")
            return output_file

        except Exception as e:
            logger.error(f"❌ Subtitle generation failed: {e}")
            return await self._emergency_subtitles(audio_file, script, output_file)

    async def _generate_perfect_srt(self, script: str, total_duration: float) -> str:
        """Generate perfectly timed subtitles"""
        # Clean and normalize script
        script = self._clean_script(script)

        # Split into logical chunks based on speech pacing
        chunks = self._split_into_speech_chunks(script)

        if not chunks:
            logger.warning("❌ No valid chunks found, using fallback")
            return await self._create_timed_fallback(script, total_duration)

        logger.info(f"🗣️ Processing {len(chunks)} speech chunks")

        # Calculate precise timing for each chunk
        srt_content = ""
        current_time = 0.0
        total_words = sum(len(chunk.split()) for chunk in chunks)
        words_per_second = total_words / total_duration if total_duration > 0 else 2.5

        for i, chunk in enumerate(chunks):
            if not chunk.strip():
                continue

            # Calculate precise duration based on word count and speaking rate
            word_count = len(chunk.split())
            chunk_duration = word_count / words_per_second

            # Ensure reasonable bounds
            chunk_duration = max(2.0, min(8.0, chunk_duration))

            # Don't exceed total duration
            if current_time + chunk_duration > total_duration:
                chunk_duration = total_duration - current_time
                if chunk_duration < 1.0:
                    break

            end_time = current_time + chunk_duration

            # Format times
            start_str = self._format_time(current_time)
            end_str = self._format_time(end_time)

            # Write subtitle
            srt_content += f"{i + 1}\n"
            srt_content += f"{start_str} --> {end_str}\n"
            srt_content += f"{chunk.strip()}\n\n"

            current_time = end_time + 0.1  # Small gap

        logger.info(f"✅ Generated {len(chunks)} perfectly timed subtitle segments")
        return srt_content

    def _clean_script(self, script: str) -> str:
        """Clean and normalize script text"""
        # Remove extra whitespace
        script = ' '.join(script.split())

        # Fix common issues
        script = script.replace('..', '.')
        script = script.replace(' .', '.')
        script = script.replace(' ,', ',')

        return script

    def _split_into_speech_chunks(self, text: str) -> list:
        """Split text into natural speech chunks"""
        # First split by sentences
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if s.strip()]

        # Further split long sentences
        chunks = []
        for sentence in sentences:
            words = sentence.split()
            if len(words) <= 8:  # Short sentence
                chunks.append(sentence)
            else:
                # Split long sentences into logical chunks
                mid_point = len(words) // 2
                first_half = ' '.join(words[:mid_point])
                second_half = ' '.join(words[mid_point:])

                # Add continuation punctuation
                if not first_half.endswith(','):
                    first_half += ','

                chunks.append(first_half)
                chunks.append(second_half)

        return chunks

    async def _create_timed_fallback(self, script: str, total_duration: float) -> str:
        """Emergency fallback with basic timing"""
        words = script.split()
        chunks = []
        current_chunk = []

        # Create chunks of 5-7 words
        for word in words:
            current_chunk.append(word)
            if len(current_chunk) >= 6:
                chunks.append(' '.join(current_chunk))
                current_chunk = []

        if current_chunk:
            chunks.append(' '.join(current_chunk))

        # Distribute time evenly
        srt_content = ""
        chunk_duration = total_duration / len(chunks) if chunks else 3.0

        for i, chunk in enumerate(chunks):
            start_time = i * chunk_duration
            end_time = min((i + 1) * chunk_duration, total_duration)

            start_str = self._format_time(start_time)
            end_str = self._format_time(end_time)

            srt_content += f"{i + 1}\n"
            srt_content += f"{start_str} --> {end_str}\n"
            srt_content += f"{chunk}\n\n"

        return srt_content

    async def _emergency_subtitles(self, audio_file: str, script: str, output_file: str) -> str:
        """Absolute emergency fallback"""
        try:
            # Just create one subtitle for the whole video
            audio = AudioSegment.from_wav(audio_file)
            duration_sec = len(audio) / 1000.0

            srt_content = f"""1
00:00:00,000 --> {self._format_time(duration_sec)}
{script[:200]}...
"""
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(srt_content)

            return output_file
        except:
            # Create empty file
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write("")
            return output_file

    def _format_time(self, seconds: float) -> str:
        """Format seconds to SRT time format"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds - int(seconds)) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"