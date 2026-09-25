import os
import logging
import random
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import textwrap

logger = logging.getLogger(__name__)


class ProfessionalThumbnailGenerator:
    def __init__(self, config):
        self.config = config
        self.possible_bg_dirs = [
            Path("assets/backgrounds"),
            Path("assets/background images"),
            Path("assets/images"),
            Path("backgrounds"),
            Path("background images")
        ]

    async def generate_clickable_thumbnail(self, video_path: str, topic: str, output_path: str = None):
        """Generate a highly clickable, professional thumbnail"""
        try:
            if output_path is None:
                output_path = video_path.replace('.mp4', '_thumbnail.jpg')

            logger.info(f"🎯 Generating clickable thumbnail for: {topic}")

            # Load background images from assets
            background = await self._load_assets_background()
            if background is None:
                background = await self._create_compelling_background(topic)

            # Ensure proper dimensions (1280x720 for thumbnails)
            background = cv2.resize(background, (1280, 720))

            # Convert to PIL for advanced text rendering
            background_rgb = cv2.cvtColor(background, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(background_rgb)

            # Create drawing context
            draw = ImageDraw.Draw(pil_image)

            # Add design elements with proper spacing
            pil_image = await self._add_main_title(draw, pil_image, topic)
            pil_image = await self._add_subtitle(draw, pil_image, topic)
            pil_image = await self._add_medical_elements(draw, pil_image)
            pil_image = await self._add_urgency_elements(draw, pil_image)
            pil_image = await self._add_branding(draw, pil_image)

            # Save the thumbnail
            pil_image.save(output_path, 'JPEG', quality=95)
            logger.info(f"✅ Professional thumbnail created: {output_path}")

            return output_path

        except Exception as e:
            logger.error(f"❌ Professional thumbnail failed: {e}")
            return await self._create_fallback_thumbnail(video_path, topic, output_path)

    async def _load_assets_background(self):
        """Load background images from assets folder"""
        try:
            image_files = []

            for bg_dir in self.possible_bg_dirs:
                if bg_dir.exists():
                    logger.info(f"📁 Scanning directory: {bg_dir}")
                    for ext in ['*.jpg', '*.jpeg', '*.png', '*.bmp', '*.webp']:
                        found_files = list(bg_dir.glob(ext))
                        if found_files:
                            image_files.extend(found_files)
                            logger.info(f"✅ Found {len(found_files)} images in {bg_dir}")

            if not image_files:
                logger.warning("❌ No background images found in assets")
                return None

            # Select a random image
            selected_image = random.choice(image_files)
            logger.info(f"🖼️ Using background image: {selected_image}")

            # Load and resize the image
            img = cv2.imread(str(selected_image))
            if img is not None:
                # Resize to thumbnail dimensions without squeezing
                height, width = img.shape[:2]
                target_width, target_height = 1280, 720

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
                    return cropped
                else:
                    # Pad if smaller
                    padded = np.zeros((target_height, target_width, 3), dtype=np.uint8)
                    start_y = (target_height - new_height) // 2
                    start_x = (target_width - new_width) // 2
                    padded[start_y:start_y + new_height, start_x:start_x + new_width] = resized
                    return padded

            return None

        except Exception as e:
            logger.error(f"❌ Error loading assets background: {e}")
            return None

    async def _add_main_title(self, draw, image, topic):
        """Add the main title with proper spacing"""
        try:
            # Use smaller font to prevent overlapping
            try:
                title_font = ImageFont.truetype("arialbd.ttf", 48)  # Reduced from 72
                subtitle_font = ImageFont.truetype("arial.ttf", 28)  # Reduced from 36
            except:
                title_font = ImageFont.load_default()
                subtitle_font = ImageFont.load_default()

            # Clean and format topic
            clean_topic = topic.replace('_', ' ').title()

            # Wrap text with smaller width to prevent overflow
            wrapped_title = textwrap.fill(clean_topic, width=25)  # Reduced from 20
            lines = wrapped_title.split('\n')

            # Calculate positions with proper spacing
            total_height = 0
            line_heights = []

            for line in lines:
                bbox = draw.textbbox((0, 0), line, font=title_font)
                line_height = bbox[3] - bbox[1]
                line_heights.append(line_height)
                total_height += line_height + 10  # Add spacing between lines

            # Position in upper third with margin
            start_y = 40  # Increased from 30

            # Draw each line with proper spacing
            for i, line in enumerate(lines):
                bbox = draw.textbbox((0, 0), line, font=title_font)
                text_width = bbox[2] - bbox[0]

                # Center the text
                x = (image.width - text_width) // 2
                y = start_y + sum(line_heights[:i]) + (i * 15)  # Increased spacing

                # Draw text shadow
                shadow_color = (0, 0, 0, 180)
                for offset_x, offset_y in [(2, 2), (2, -2), (-2, 2), (-2, -2)]:
                    draw.text((x + offset_x, y + offset_y), line, font=title_font, fill=shadow_color)

                # Choose text color based on topic
                if 'pregnancy' in topic.lower() or 'baby' in topic.lower():
                    text_color = (255, 105, 180)  # Hot pink
                elif 'medical' in topic.lower() or 'health' in topic.lower():
                    text_color = (30, 144, 255)  # Dodger blue
                elif 'emergency' in topic.lower() or 'urgent' in topic.lower():
                    text_color = (255, 0, 0)  # Red
                else:
                    text_color = (50, 205, 50)  # Lime green

                # Draw main text
                draw.text((x, y), line, font=title_font, fill=text_color)

            return image

        except Exception as e:
            logger.warning(f"Title rendering failed: {e}")
            return image