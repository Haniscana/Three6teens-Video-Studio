import asyncio
import logging
import aiohttp
import random
import os
from pathlib import Path
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class ProImageGenerator:
    def __init__(self, config):
        self.config = config
        # Use only fast sources
        self.sources = [
            self._create_fast_gradient,  # Always works and is fast
            self._try_unsplash_source_fast,  # Fast version
        ]

    async def generate_background(self, topic: str, output_path: str, width: int = 1920, height: int = 1080) -> str:
        """Generate background image quickly"""
        logger.info(f"🎨 Generating background for: {topic}")

        # Ensure output directory exists
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        # Try each source quickly
        for source in self.sources:
            try:
                result = await asyncio.wait_for(
                    source(topic, output_path, width, height),
                    timeout=5.0  # 5 second timeout per source
                )
                if result and os.path.exists(result):
                    file_size = os.path.getsize(result)
                    if file_size > 1000:
                        return result
            except (asyncio.TimeoutError, Exception) as e:
                continue

        # Final fallback
        return await self._create_fast_gradient(topic, output_path, width, height)

    async def _create_fast_gradient(self, topic: str, output_path: str, width: int, height: int) -> str:
        """Create gradient background quickly"""
        try:
            # Medical-themed color pairs
            medical_colors = [
                [(65, 105, 225), (135, 206, 250)],  # Blue theme
                [(50, 205, 50), (144, 238, 144)],  # Green theme
                [(255, 182, 193), (255, 105, 180)],  # Pink theme
                [(138, 43, 226), (186, 85, 211)]  # Purple theme
            ]

            # Select colors based on topic
            topic_lower = topic.lower()
            if any(word in topic_lower for word in ['pregnancy', 'baby', 'mother']):
                colors = medical_colors[2]  # Pink
            elif any(word in topic_lower for word in ['health', 'care', 'medical']):
                colors = medical_colors[1]  # Green
            elif any(word in topic_lower for word in ['clinic', 'hospital', 'doctor']):
                colors = medical_colors[0]  # Blue
            else:
                colors = random.choice(medical_colors)

            # Create gradient quickly
            background = np.zeros((height, width, 3), dtype=np.uint8)

            for y in range(height):
                factor = y / height
                b = int(colors[0][0] * (1 - factor) + colors[1][0] * factor)
                g = int(colors[0][1] * (1 - factor) + colors[1][1] * factor)
                r = int(colors[0][2] * (1 - factor) + colors[1][2] * factor)
                background[y, :] = [b, g, r]

            # Quick blur
            background = cv2.GaussianBlur(background, (3, 3), 0)

            cv2.imwrite(output_path, background, [cv2.IMWRITE_JPEG_QUALITY, 90])
            return output_path

        except Exception as e:
            # Ultimate fast fallback
            background = np.ones((height, width, 3), dtype=np.uint8) * [41, 128, 185]  # Solid blue
            cv2.imwrite(output_path, background)
            return output_path

    async def _try_unsplash_source_fast(self, topic: str, output_path: str, width: int, height: int) -> str:
        """Fast Unsplash source with short timeout"""
        try:
            url = f"https://source.unsplash.com/featured/{width}x{height}/?medical,health"

            timeout = aiohttp.ClientTimeout(total=3.0)  # 3 second timeout
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        image_data = await response.read()
                        if len(image_data) > 1000:
                            with open(output_path, 'wb') as f:
                                f.write(image_data)
                            return output_path
            raise Exception("No image received")
        except Exception as e:
            raise Exception(f"Unsplash failed: {e}")