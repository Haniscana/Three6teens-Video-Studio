import cv2
import numpy as np
import os
from pathlib import Path

class ThumbnailEnhancer:
    def __init__(self, config):
        self.config = config

    async def create_professional_thumbnail(self, video_path: str, topic: str) -> str:
        """Create professional YouTube-style thumbnail"""
        try:
            # Extract frame from video
            base_frame = await self._extract_video_frame(video_path)
            if base_frame is None:
                return await self._create_fallback_thumbnail(topic)

            # Enhance the thumbnail
            enhanced = await self._enhance_thumbnail_design(base_frame, topic)
            return enhanced

        except Exception as e:
            logger.error(f"❌ Thumbnail creation failed: {e}")
            return await self._create_fallback_thumbnail(topic)

    async def _extract_video_frame(self, video_path: str):
        """Extract a good frame from video"""
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None

        # Get middle frame
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        middle_frame = total_frames // 2
        cap.set(cv2.CAP_PROP_POS_FRAMES, middle_frame)

        ret, frame = cap.read()
        cap.release()

        return frame if ret else None

    async def _enhance_thumbnail_design(self, frame, topic: str) -> str:
        """Add professional design elements"""
        # Resize for YouTube thumbnail (1280x720)
        frame = cv2.resize(frame, (1280, 720))

        # Add dark overlay for better text visibility
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (1280, 720), (0, 0, 0), -1)
        frame = cv2.addWeighted(overlay, 0.3, frame, 0.7, 0)

        # Clean topic for title
        clean_topic = topic.replace("The Future of", "").replace("Future of", "").strip()
        main_title = "Easy Medics Daily"
        subtitle = clean_topic[:30] + "..." if len(clean_topic) > 30 else clean_topic

        # Add main title (yellow)
        frame = self._add_text(frame, main_title, (640, 200),
                              font_scale=2.5, color=(0, 255, 255), thickness=4)

        # Add subtitle (white)
        frame = self._add_text(frame, subtitle, (640, 280),
                              font_scale=1.8, color=(255, 255, 255), thickness=3)

        # Add "WATCH NOW" in red
        frame = self._add_text(frame, "WATCH NOW", (640, 500),
                              font_scale=1.5, color=(0, 0, 255), thickness=3)

        # Add channel branding
        frame = self._add_text(frame, "Medical Education Made Simple", (640, 600),
                              font_scale=1.0, color=(200, 200, 200), thickness=2)

        # Save the thumbnail
        output_path = video_path.replace('.mp4', '_professional_thumb.jpg')
        cv2.imwrite(output_path, frame)
        return output_path

    def _add_text(self, frame, text, position, font_scale=1.0, color=(255, 255, 255), thickness=2):
        """Add text to image with proper centering"""
        font = cv2.FONT_HERSHEY_SIMPLEX
        text_size = cv2.getTextSize(text, font, font_scale, thickness)[0]
        text_x = position[0] - text_size[0] // 2
        text_y = position[1] + text_size[1] // 2

        # Add text with shadow for better visibility
        cv2.putText(frame, text, (text_x + 2, text_y + 2), font, font_scale, (0, 0, 0), thickness + 1)
        cv2.putText(frame, text, (text_x, text_y), font, font_scale, color, thickness)

        return frame

    async def _create_fallback_thumbnail(self, topic: str) -> str:
        """Create simple fallback thumbnail"""
        # Create a simple colored background
        img = np.zeros((720, 1280, 3), dtype=np.uint8)
        img[:] = (50, 50, 150)  # Blue background

        # Add text
        img = self._add_text(img, "Easy Medics Daily", (640, 200),
                            font_scale=2.0, color=(0, 255, 255), thickness=3)
        img = self._add_text(img, topic[:40], (640, 300),
                            font_scale=1.2, color=(255, 255, 255), thickness=2)
        img = self._add_text(img, "WATCH NOW", (640, 400),
                            font_scale=1.5, color=(0, 0, 255), thickness=3)

        output_path = f"fallback_thumbnail_{hash(topic)}.jpg"
        cv2.imwrite(output_path, img)
        return output_path