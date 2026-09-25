import os
import logging
import random
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

class UltimateThumbnailMaker:
    def __init__(self, config):
        self.config = config

    async def create_clickable_thumbnail(self, video_path: str, topic: str, output_path: str = None):
        """CREATE ULTRA-CLICKABLE THUMBNAIL WITH TEXT AND VISUALS"""
        try:
            if output_path is None:
                output_path = video_path.replace('.mp4', '_thumbnail.jpg')

            logger.info(f"🎯 CREATING ULTRA-CLICKABLE THUMBNAIL: {topic}")

            # STEP 1: Create or load background
            background = await self._create_awesome_background(topic)

            # STEP 2: Convert to PIL for text rendering
            background_rgb = cv2.cvtColor(background, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(background_rgb)
            draw = ImageDraw.Draw(pil_image)

            # STEP 3: ADD ALL VISUAL ELEMENTS
            pil_image = await self._add_main_title(draw, pil_image, topic)
            pil_image = await self._add_attention_elements(draw, pil_image)
            pil_image = await self._add_medical_badges(draw, pil_image, topic)
            pil_image = await self._add_urgency_elements(draw, pil_image)
            pil_image = await self._add_branding(draw, pil_image)

            # STEP 4: Save
            pil_image.save(output_path, 'JPEG', quality=95)
            logger.info(f"✅ ULTRA-THUMBNAIL CREATED: {output_path}")

            return output_path

        except Exception as e:
            logger.error(f"❌ Thumbnail failed: {e}")
            return await self._emergency_thumbnail(video_path, topic, output_path)

    async def _create_awesome_background(self, topic: str):
        """Create visually stunning background"""
        width, height = 1280, 720

        # Try to load from assets first
        assets_bg = await self._load_assets_background()
        if assets_bg is not None:
            return assets_bg

        # Create amazing generated background
        background = np.zeros((height, width, 3), dtype=np.uint8)

        # Choose color scheme based on topic
        if 'testosterone' in topic.lower() or 'male' in topic.lower():
            # Blue/orange contrast for male health
            colors = [(30, 144, 255), (255, 140, 0), (70, 130, 180)]  # Blue, Orange, Steel Blue
        elif 'medical' in topic.lower() or 'health' in topic.lower():
            # Professional medical colors
            colors = [(0, 128, 128), (255, 255, 255), (30, 144, 255)]  # Teal, White, Blue
        else:
            # Default attractive colors
            colors = [(138, 43, 226), (30, 144, 255), (50, 205, 50)]  # Purple, Blue, Green

        # Create complex gradient
        for y in range(height):
            for x in range(width):
                # Multiple gradient influences
                vertical = y / height
                horizontal = x / width
                diagonal = (x + y) / (width + height)
                radial = np.sqrt((x-width/2)**2 + (y-height/2)**2) / (width/2)

                # Combine influences
                r_factor = (vertical + horizontal + diagonal) / 3
                g_factor = (vertical + radial + diagonal) / 3
                b_factor = (horizontal + radial) / 2

                # Blend colors
                r = int(colors[0][2]*(1-r_factor) + colors[1][2]*r_factor)
                g = int(colors[0][1]*(1-g_factor) + colors[1][1]*g_factor)
                b = int(colors[0][0]*(1-b_factor) + colors[1][0]*b_factor)

                background[y, x] = [b, g, r]

        # Add visual elements
        background = self._add_abstract_shapes(background)
        background = self._add_light_effects(background)

        return background

    async def _load_assets_background(self):
        """Try to load background from assets"""
        try:
            locations = ["assets/backgrounds", "assets/background images", "assets/images"]

            for location in locations:
                path = Path(location)
                if path.exists():
                    images = list(path.glob("*.jpg")) + list(path.glob("*.png")) + list(path.glob("*.jpeg"))
                    if images:
                        selected = random.choice(images)
                        img = cv2.imread(str(selected))
                        if img is not None:
                            img = cv2.resize(img, (1280, 720))
                            logger.info(f"🖼️ Using assets background: {selected}")
                            return img
            return None
        except:
            return None

    def _add_abstract_shapes(self, background):
        """Add professional abstract shapes"""
        height, width = background.shape[:2]

        # Add circles
        for i in range(4):
            center_x = random.randint(100, width-100)
            center_y = random.randint(100, height-100)
            radius = random.randint(50, 150)
            color = (255, 255, 255, 30)  # Semi-transparent white

            overlay = background.copy()
            cv2.circle(overlay, (center_x, center_y), radius, color, -1)
            cv2.addWeighted(overlay, 0.2, background, 0.8, 0, background)

        return background

    def _add_light_effects(self, background):
        """Add professional light effects"""
        # Create light bloom effect
        kernel = np.ones((5,5), np.float32)/25
        blurred = cv2.filter2D(background, -1, kernel)
        cv2.addWeighted(background, 0.7, blurred, 0.3, 0, background)

        return background

    async def _add_main_title(self, draw, image, topic):
        """ADD BIG, BOLD, ATTRACTIVE TITLE"""
        try:
            # Clean topic for display
            clean_topic = topic.replace('_', ' ').title()

            # Use large, bold font
            try:
                # Try to use system fonts
                title_font = ImageFont.truetype("arialbd.ttf", 58)  # LARGE AND BOLD
                subtitle_font = ImageFont.truetype("arial.ttf", 32)
            except:
                # Fallback to default
                title_font = ImageFont.load_default()
                subtitle_font = ImageFont.load_default()

            # Split into lines (max 4 words per line)
            words = clean_topic.split()
            lines = []
            current_line = []

            for word in words:
                current_line.append(word)
                if len(current_line) >= 4 or len(' '.join(current_line)) > 25:
                    lines.append(' '.join(current_line))
                    current_line = []

            if current_line:
                lines.append(' '.join(current_line))

            # Keep only first 3 lines max
            lines = lines[:3]

            # Calculate positioning
            total_height = len(lines) * 70
            start_y = 80

            # Draw each line with effects
            for i, line in enumerate(lines):
                # Get text size
                bbox = draw.textbbox((0, 0), line, font=title_font)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]

                # Center position
                x = (image.width - text_width) // 2
                y = start_y + (i * 70)

                # Draw multiple shadows for 3D effect
                shadow_colors = [(0, 0, 0), (0, 0, 0), (0, 0, 0)]
                for dx, dy, color in [(3, 3, shadow_colors[0]), (2, 2, shadow_colors[1]), (1, 1, shadow_colors[2])]:
                    draw.text((x + dx, y + dy), line, font=title_font, fill=color)

                # Draw main text with gradient effect
                if 'testosterone' in topic.lower():
                    text_color = (255, 140, 0)  # Orange for male health
                else:
                    text_color = (255, 255, 255)  # White

                draw.text((x, y), line, font=title_font, fill=text_color)

            return image

        except Exception as e:
            logger.warning(f"Title failed: {e}")
            return image

    async def _add_attention_elements(self, draw, image):
        """ADD EYE-CATCHING ELEMENTS"""
        try:
            width, height = image.width, image.height

            # Add "WATCH NOW" badge
            badge_text = "WATCH NOW"
            try:
                badge_font = ImageFont.truetype("arialbd.ttf", 36)
            except:
                badge_font = ImageFont.load_default()

            bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
            text_width = bbox[2] - bbox[0]

            # Position at top-right
            badge_x = width - text_width - 40
            badge_y = 40

            # Draw red badge background
            padding = 20
            draw.rounded_rectangle([
                badge_x - padding, badge_y - padding,
                badge_x + text_width + padding, badge_y + (bbox[3]-bbox[1]) + padding
            ], radius=15, fill=(255, 0, 0))  # Bright red

            # Draw badge text
            draw.text((badge_x, badge_y), badge_text, font=badge_font, fill=(255, 255, 255))

            return image

        except Exception as e:
            logger.warning(f"Attention elements failed: {e}")
            return image

    async def _add_medical_badges(self, draw, image, topic):
        """ADD MEDICAL/PROFESSIONAL BADGES"""
        try:
            width, height = image.width, image.height

            # Medical cross
            cross_size = 40
            cross_x, cross_y = 50, 50

            # Draw cross (horizontal)
            draw.rectangle([
                cross_x - cross_size//2, cross_y - 8,
                cross_x + cross_size//2, cross_y + 8
            ], fill=(255, 255, 255))

            # Draw cross (vertical)
            draw.rectangle([
                cross_x - 8, cross_y - cross_size//2,
                cross_x + 8, cross_y + cross_size//2
            ], fill=(255, 255, 255))

            # "MEDICAL" badge
            medical_text = "MEDICAL"
            try:
                medical_font = ImageFont.truetype("arialbd.ttf", 24)
            except:
                medical_font = ImageFont.load_default()

            med_bbox = draw.textbbox((0, 0), medical_text, font=medical_font)
            med_x = cross_x + cross_size//2 + 20
            med_y = cross_y - (med_bbox[3]-med_bbox[1])//2

            draw.text((med_x, med_y), medical_text, font=medical_font, fill=(255, 255, 255))

            return image

        except Exception as e:
            logger.warning(f"Medical badges failed: {e}")
            return image

    async def _add_urgency_elements(self, draw, image):
        """ADD URGENCY AND CALL-TO-ACTION"""
        try:
            width, height = image.width, image.height

            # Bottom call-to-action
            cta_text = "ESSENTIAL INFORMATION"
            try:
                cta_font = ImageFont.truetype("arialbd.ttf", 28)
            except:
                cta_font = ImageFont.load_default()

            cta_bbox = draw.textbbox((0, 0), cta_text, font=cta_font)
            cta_x = (width - (cta_bbox[2]-cta_bbox[0])) // 2
            cta_y = height - 100

            # Background for CTA
            padding = 15
            draw.rectangle([
                cta_x - padding, cta_y - padding,
                cta_x + (cta_bbox[2]-cta_bbox[0]) + padding, cta_y + (cta_bbox[3]-cta_bbox[1]) + padding
            ], fill=(0, 0, 0, 180))

            # CTA text
            draw.text((cta_x, cta_y), cta_text, font=cta_font, fill=(255, 255, 0))  # Yellow for attention

            return image

        except Exception as e:
            logger.warning(f"Urgency elements failed: {e}")
            return image

    async def _add_branding(self, draw, image):
        """ADD PROFESSIONAL BRANDING"""
        try:
            branding_text = "Health Education Pro"
            try:
                brand_font = ImageFont.truetype("arial.ttf", 20)
            except:
                brand_font = ImageFont.load_default()

            brand_bbox = draw.textbbox((0, 0), branding_text, font=brand_font)
            brand_x = 30
            brand_y = image.height - 40

            draw.text((brand_x, brand_y), branding_text, font=brand_font, fill=(200, 200, 200))

            return image

        except Exception as e:
            logger.warning(f"Branding failed: {e}")
            return image

    async def _emergency_thumbnail(self, video_path, topic, output_path):
        """EMERGENCY thumbnail creation"""
        try:
            width, height = 1280, 720

            # Create simple but effective thumbnail
            background = np.zeros((height, width, 3), dtype=np.uint8)

            # Color based on topic
            if 'testosterone' in topic.lower():
                background[:] = [30, 144, 255]  # Blue
                text_color = (255, 140, 0)      # Orange
            else:
                background[:] = [138, 43, 226]  # Purple
                text_color = (255, 255, 255)    # White

            # Add text
            font = cv2.FONT_HERSHEY_SIMPLEX
            text = topic[:40]  # First 40 chars

            # Calculate text size and position
            text_size = cv2.getTextSize(text, font, 1.5, 3)[0]
            text_x = (width - text_size[0]) // 2
            text_y = (height + text_size[1]) // 2

            # Draw text with shadow
            cv2.putText(background, text, (text_x + 3, text_y + 3), font, 1.5, (0, 0, 0), 3)
            cv2.putText(background, text, (text_x, text_y), font, 1.5, text_color, 3)

            # Add "WATCH NOW" badge
            cv2.putText(background, "WATCH NOW", (width - 250, 80), font, 1.2, (255, 255, 255), 2)

            cv2.imwrite(output_path, background, [cv2.IMWRITE_JPEG_QUALITY, 95])
            logger.info(f"✅ EMERGENCY thumbnail created: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"💥 Emergency thumbnail failed: {e}")
            return None