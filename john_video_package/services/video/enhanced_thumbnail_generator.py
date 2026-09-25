# john_video_package/services/video/enhanced_thumbnail_generator.py
import cv2
import numpy as np
import os
import random
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class EnhancedThumbnailGenerator:
    def __init__(self, config=None, workspace=None):
        self.config = config or {}
        self.workspace = workspace
        self.margin = 60
        self.width = 1280
        self.height = 720
        # FIXED: Change from 'backgrounds' to 'thumbnail_backgrounds'
        self.asset_base_paths = [
            Path("assets/thumbnail_backgrounds"),
            Path("../assets/thumbnail_backgrounds"),
            Path("./assets/thumbnail_backgrounds"),
            Path("john_video_package/assets/thumbnail_backgrounds"),
            Path.cwd() / "assets" / "thumbnail_backgrounds"
        ]
    async def create_thumbnail(self, topic: str, video_path: str = None, style: str = "medical") -> str:
        """Create CLEAN, clickable thumbnail with minimal text"""
        try:
            logger.info(f"🎨 Creating clean thumbnail for: {topic}")

            # 1. Get background from assets
            background = await self._get_background_image(topic)
            if background is None:
                logger.error("❌ Failed to get background image")
                return await self._create_emergency_thumbnail(topic)

            # 2. Add ONLY essential elements
            thumbnail = self._add_clean_design_elements(background, topic, style)

            # 3. Create output path
            output_path = self._create_output_path(topic, video_path)

            # 4. Save with high quality
            success = cv2.imwrite(output_path, thumbnail, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if success and os.path.exists(output_path):
                file_size = os.path.getsize(output_path)
                logger.info(f"✅ Clean thumbnail created: {output_path} ({file_size} bytes)")
                return output_path
            else:
                logger.error(f"❌ Failed to save thumbnail: {output_path}")
                return await self._create_emergency_thumbnail(topic)

        except Exception as e:
            logger.error(f"❌ Thumbnail creation failed: {e}")
            return await self._create_emergency_thumbnail(topic)

    def _create_output_path(self, topic: str, video_path: str = None):
        """Create output path compatible with pipeline"""
        import uuid as _uuid
        # Create safe filename with uuid suffix to prevent same-topic collisions
        safe_topic = "".join(c for c in topic if c.isalnum() or c in (' ', '-', '_')).rstrip()
        safe_topic = safe_topic.replace(' ', '_')[:50]
        _uid = _uuid.uuid4().hex[:6]

        # Determine output directory
        if video_path and os.path.exists(os.path.dirname(video_path)):
            output_dir = os.path.dirname(video_path)
        elif self.workspace:
            output_dir = str(self.workspace.get_thumbnail_dir())
            os.makedirs(output_dir, exist_ok=True)
        else:
            output_dir = "enhanced_thumbnails"
            os.makedirs(output_dir, exist_ok=True)

        output_filename = f"thumbnail_{safe_topic}_{_uid}.jpg"
        output_path = os.path.join(output_dir, output_filename)

        return output_path

    async def _get_background_image(self, topic: str) -> Optional[np.ndarray]:
        """Get background image from assets/backgrounds with multiple fallbacks"""
        try:
            # Find backgrounds directory
            backgrounds_dir = None
            for path in self.asset_base_paths:
                if path.exists() and path.is_dir():
                    backgrounds_dir = path
                    logger.info(f"📁 Found backgrounds directory: {backgrounds_dir}")
                    break

            if not backgrounds_dir:
                logger.warning("❌ No backgrounds folder found in any location")
                return self._create_gradient_background()

            # Get all image files
            image_files = []
            for ext in ['*.jpg', '*.jpeg', '*.png', '*.webp', '*.bmp']:
                image_files.extend(backgrounds_dir.glob(ext))
                image_files.extend(backgrounds_dir.glob(ext.upper()))

            if not image_files:
                logger.warning(f"📁 No images found in: {backgrounds_dir}")
                return self._create_gradient_background()

            logger.info(f"🎨 Found {len(image_files)} background images")

            # Pick random image
            chosen_image = random.choice(image_files)
            logger.info(f"🎯 Using background: {chosen_image}")

            # Load and process image
            img = cv2.imread(str(chosen_image))
            if img is None:
                logger.error(f"❌ Failed to load image: {chosen_image}")
                return self._create_gradient_background()

            # Resize and enhance
            img = cv2.resize(img, (self.width, self.height))
            img = self._enhance_image(img)

            return img

        except Exception as e:
            logger.error(f"💥 Background loading failed: {e}")
            return self._create_gradient_background()

    def _create_gradient_background(self) -> np.ndarray:
        """Create beautiful gradient background as fallback"""
        bg = np.zeros((self.height, self.width, 3), dtype=np.uint8)

        # Create blue-to-purple gradient
        for y in range(self.height):
            # Blue component decreases, red increases
            blue = int(150 - y * 0.1)
            green = int(100 - y * 0.05)
            red = int(100 + y * 0.15)

            # Ensure values are in valid range
            blue = max(0, min(255, blue))
            green = max(0, min(255, green))
            red = max(0, min(255, red))

            bg[y] = (blue, green, red)

        return bg

    def _enhance_image(self, img: np.ndarray) -> np.ndarray:
        """Enhance background image with color correction and sharpening"""
        try:
            # Increase saturation
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            hsv[:, :, 1] = cv2.multiply(hsv[:, :, 1], 1.3)  # Increase saturation
            hsv[:, :, 2] = cv2.multiply(hsv[:, :, 2], 1.1)  # Increase brightness
            img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

            # Apply slight sharpening
            kernel = np.array([[-1, -1, -1],
                               [-1, 9, -1],
                               [-1, -1, -1]])
            img = cv2.filter2D(img, -1, kernel)

            return img
        except Exception as e:
            logger.warning(f"⚠️ Image enhancement failed: {e}")
            return img

    def _add_clean_design_elements(self, background: np.ndarray, topic: str, style: str) -> np.ndarray:
        """Add ONLY essential elements for maximum clickability"""
        img = background.copy()

        # Add subtle dark overlay for better text readability
        overlay = img.copy()
        cv2.rectangle(overlay, (0, 0), (self.width, self.height), (0, 0, 0), -1)
        img = cv2.addWeighted(overlay, 0.3, img, 0.7, 0)

        # Add ONLY the main topic title - nothing else!
        self._add_clean_topic_title(img, topic, self.width // 2, self.height // 2)

        # Add small channel branding in corner (optional)
        self._add_small_channel_brand(img, "Easy Medics", 80, 60)

        return img

    def _add_clean_topic_title(self, img: np.ndarray, topic: str, x: int, y: int):
        """Add clean, bold topic title with better text handling"""
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 2.2  # Slightly smaller to fit more text
        thickness = 6
        text_color = (255, 255, 255)  # White
        shadow_color = (0, 100, 255)  # Blue shadow
        max_width = self.width - (2 * self.margin)

        # BETTER TEXT SPLITTING - allow more words
        words = topic.split()
        lines = []
        current_line = []

        for word in words:
            test_line = ' '.join(current_line + [word])
            test_size = cv2.getTextSize(test_line, font, font_scale, thickness)[0]

            # Allow longer lines but max 3 lines total
            if test_size[0] <= max_width * 1.1 and len(lines) < 3:  # 10% overflow allowed
                current_line.append(word)
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                current_line = [word]
                if len(lines) == 3:  # Max 3 lines
                    # Add "..." to last line if truncated
                    if current_line:
                        last_line = ' '.join(current_line[:2]) + "..."
                        lines.append(last_line)
                    break

        if current_line and len(lines) < 3:
            lines.append(' '.join(current_line))

        # Adjust line spacing based on number of lines
        if len(lines) == 1:
            line_height = 0
            start_y = y
        elif len(lines) == 2:
            line_height = 80
            start_y = y - line_height // 2
        else:  # 3 lines
            line_height = 70
            start_y = y - line_height

        for i, line in enumerate(lines):
            line_y = start_y + i * line_height
            self._add_clean_text_line(img, line, x, line_y, font_scale, text_color, shadow_color, thickness)

    def _add_clean_text_line(self, img: np.ndarray, text: str, x: int, y: int,
                             font_scale: float, text_color: tuple, shadow_color: tuple, thickness: int):
        """Add single line of clean, impactful text"""
        font = cv2.FONT_HERSHEY_SIMPLEX
        text_size = cv2.getTextSize(text, font, font_scale, thickness)[0]
        text_x = x - text_size[0] // 2
        text_y = y + text_size[1] // 2

        # Ensure text stays within bounds
        text_x = max(self.margin, min(text_x, self.width - text_size[0] - self.margin))

        # Clean shadow for readability
        cv2.putText(img, text, (text_x + 4, text_y + 4), font, font_scale, shadow_color, thickness + 4)

        # Main text - bold and clean
        cv2.putText(img, text, (text_x, text_y), font, font_scale, text_color, thickness)

    def _add_small_channel_brand(self, img: np.ndarray, text: str, x: int, y: int):
        """Add small, subtle channel branding"""
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 1.0
        thickness = 2
        color = (255, 255, 255)  # White

        # Semi-transparent background for text
        text_size = cv2.getTextSize(text, font, font_scale, thickness)[0]
        bg_x1 = max(10, x - 10)
        bg_y1 = max(10, y - text_size[1] - 5)
        bg_x2 = min(self.width - 10, bg_x1 + text_size[0] + 20)
        bg_y2 = min(self.height - 10, bg_y1 + text_size[1] + 10)

        overlay = img.copy()
        cv2.rectangle(overlay, (bg_x1, bg_y1), (bg_x2, bg_y2), (0, 0, 0), -1)
        img = cv2.addWeighted(overlay, 0.6, img, 0.4, 0)

        # Add text
        cv2.putText(img, text, (x, y), font, font_scale, color, thickness)

    async def _create_emergency_thumbnail(self, topic: str) -> str:
        """Create emergency fallback thumbnail"""
        try:
            bg = np.ones((self.height, self.width, 3), dtype=np.uint8) * 60

            # Add ONLY the topic
            font = cv2.FONT_HERSHEY_SIMPLEX
            if len(topic) > 30:
                topic = topic[:30] + "..."

            text_size = cv2.getTextSize(topic, font, 2.5, 6)[0]
            text_x = (self.width - text_size[0]) // 2
            text_y = (self.height + text_size[1]) // 2

            # Shadow
            cv2.putText(bg, topic, (text_x + 3, text_y + 3), font, 2.5, (0, 0, 0), 8)
            # Main text
            cv2.putText(bg, topic, (text_x, text_y), font, 2.5, (255, 255, 255), 6)

            # Create output
            import uuid as _uuid
            if self.workspace:
                output_dir = str(self.workspace.get_thumbnail_dir())
            else:
                output_dir = "emergency_thumbnails"
            os.makedirs(output_dir, exist_ok=True)
            safe_topic = "".join(c for c in topic if c.isalnum() or c in (' ', '-', '_')).rstrip()
            _uid = _uuid.uuid4().hex[:6]
            output_path = os.path.join(output_dir, f"emergency_{safe_topic}_{_uid}.jpg")

            cv2.imwrite(output_path, bg)
            return output_path

        except Exception as e:
            logger.error(f"💥 Emergency thumbnail failed: {e}")
            return None

    # Compatibility method for pipeline
    async def generate_thumbnail(self, video_path: str, output_path: str, title: str,
                                 style: str = "medical", background_image: str = None) -> str:
        """Alternative method signature for pipeline compatibility"""
        return await self.create_thumbnail(topic=title, video_path=video_path, style=style)