import os
import logging
import random
from pathlib import Path
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class LocalImageGenerator:
    def __init__(self, config):
        self.config = config
        # Look for background images in multiple possible locations
        self.possible_dirs = [
            Path("assets/backgrounds"),
            Path("assets/background images"),
            Path("assets/images"),
            Path("backgrounds"),
            Path("background images")
        ]

    async def get_background_images(self, topic: str, count: int = 8):  # count parameter kept for compatibility
        """Get ALL background images from your existing assets"""
        logger.info(f"🎨 Looking for ALL existing background images for: {topic}")

        # Find which directory exists and has images
        image_files = []
        actual_dir = None

        for bg_dir in self.possible_dirs:
            if bg_dir.exists():
                # Get ALL image files
                for ext in ['*.jpg', '*.jpeg', '*.png', '*.bmp', '*.webp']:
                    found_files = list(bg_dir.glob(ext))
                    if found_files:
                        image_files.extend(found_files)
                        actual_dir = bg_dir
                        logger.info(f"📁 Found {len(found_files)} {ext} images in: {bg_dir}")

        if not image_files:
            logger.warning("❌ No background images found in any directory")
            # Create emergency fallback
            return await self._create_fallback_backgrounds(8)  # Default to 8 fallbacks

        logger.info(f"✅ Found {len(image_files)} total background images in {actual_dir}")

        # USE ALL IMAGES - no sampling, no limiting by count
        selected_images = image_files  # Use ALL images found

        # Load and resize ALL images
        loaded_images = []
        failed_images = []

        for img_path in selected_images:
            try:
                img = cv2.imread(str(img_path))
                if img is not None:
                    # Resize to 1920x1080 WITHOUT squeezing - maintain aspect ratio
                    height, width = img.shape[:2]
                    target_width, target_height = 1920, 1080

                    # Calculate aspect ratio preserving resize
                    aspect_ratio = width / height
                    target_ratio = target_width / target_height

                    if aspect_ratio > target_ratio:
                        # Image is wider, fit by height
                        new_height = target_height
                        new_width = int(target_height * aspect_ratio)
                    else:
                        # Image is taller, fit by width
                        new_width = target_width
                        new_height = int(target_width / aspect_ratio)

                    # Resize
                    resized = cv2.resize(img, (new_width, new_height))

                    # Crop to exact dimensions if needed
                    if new_width > target_width or new_height > target_height:
                        start_x = (new_width - target_width) // 2
                        start_y = (new_height - target_height) // 2
                        cropped = resized[start_y:start_y + target_height, start_x:start_x + target_width]
                        loaded_images.append(cropped)
                    else:
                        # Pad if smaller
                        padded = np.zeros((target_height, target_width, 3), dtype=np.uint8)
                        start_y = (target_height - new_height) // 2
                        start_x = (target_width - new_width) // 2
                        padded[start_y:start_y + new_height, start_x:start_x + new_width] = resized
                        loaded_images.append(padded)

                    logger.info(f"✅ Loaded: {img_path.name} (original: {width}x{height} -> 1920x1080)")
                else:
                    logger.warning(f"❌ Failed to load: {img_path}")
                    failed_images.append(img_path)
            except Exception as e:
                logger.warning(f"❌ Error loading {img_path}: {e}")
                failed_images.append(img_path)

        # Log summary
        logger.info(f"🎨 Successfully loaded {len(loaded_images)} out of {len(selected_images)} background images")
        if failed_images:
            logger.warning(f"⚠️ Failed to load {len(failed_images)} images")

        # If no images were loaded successfully, create fallbacks
        if not loaded_images:
            logger.error("❌ No images could be loaded, creating fallback backgrounds")
            return await self._create_fallback_backgrounds(8)

        return loaded_images

    async def _create_fallback_backgrounds(self, count: int):
        """Create simple fallback backgrounds"""
        logger.info("🔄 Creating fallback background images")
        images = []

        colors = [
            [(30, 144, 255), (135, 206, 250)],  # Blue
            [(50, 205, 50), (144, 238, 144)],  # Green
            [(255, 182, 193), (255, 105, 180)],  # Pink
            [(186, 85, 211), (147, 112, 219)],  # Purple
            [(255, 165, 0), (255, 215, 0)],  # Orange
            [(70, 130, 180), (100, 149, 237)],  # Steel Blue
            [(106, 90, 205), (123, 104, 238)],  # Medium Purple
            [(60, 179, 113), (144, 238, 144)]  # Medium Sea Green
        ]

        for i in range(min(count, len(colors))):
            img = self._create_fallback_background(1920, 1080, "", colors[i])
            images.append(img)

        logger.info(f"🎨 Created {len(images)} fallback background images")
        return images

    def _create_fallback_background(self, width: int, height: int, topic: str, colors=None):
        """Create a simple gradient background"""
        if colors is None:
            if 'pregnancy' in topic.lower():
                colors = [(255, 182, 193), (255, 105, 180)]  # Pink
            elif 'health' in topic.lower():
                colors = [(50, 205, 50), (144, 238, 144)]  # Green
            else:
                colors = [(30, 144, 255), (135, 206, 250)]  # Blue

        background = np.zeros((height, width, 3), dtype=np.uint8)

        for y in range(height):
            factor = y / height
            b = int(colors[0][0] * (1 - factor) + colors[1][0] * factor)
            g = int(colors[0][1] * (1 - factor) + colors[1][1] * factor)
            r = int(colors[0][2] * (1 - factor) + colors[1][2] * factor)
            background[y, :] = [b, g, r]

        return background