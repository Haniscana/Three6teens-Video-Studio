import cv2
import numpy as np
import logging
from typing import Tuple, List

logger = logging.getLogger(__name__)

class EnhancedSubtitleComposer:
    """
    Renders professional subtitles with adaptive size, glow, and medical accents.
    Designed for use with the Intelligent Orchestrator and VideoComposer.
    """

    def __init__(self, config=None):
        self.config = config
        self.font = cv2.FONT_HERSHEY_SIMPLEX
        self.base_font_scale = 1.2
        self.base_thickness = 3
        self.max_lines = 3
        self.border_color = (50, 150, 255)
        self.main_color = (255, 255, 255)
        self.shadow_color = (0, 0, 0)
        self.accent_color = (255, 255, 0)
        self.padding_x = 40
        self.padding_y = 30
        self.transparency = 0.7

        # Common medical keywords
        self.medical_terms = {
            'heart', 'cardiac', 'symptoms', 'chest', 'pain', 'blood', 'pressure',
            'diabetes', 'sugar', 'insulin', 'prevention', 'treatment', 'medical',
            'emergency', 'doctor', 'hospital', 'health', 'wellness'
        }

    # -----------------------------------------
    # Main render method
    # -----------------------------------------
    def add_beautiful_subtitles(
        self,
        frame: np.ndarray,
        subtitle_text: str,
        current_time: float,
        frame_width: int,
        frame_height: int
    ) -> np.ndarray:
        """Render clean medical subtitles with dynamic backgrounds."""
        if not subtitle_text or not subtitle_text.strip():
            return frame

        text = subtitle_text.strip()
        font_scale = self._calculate_font_scale(text, frame_width)
        thickness = self._calculate_thickness(frame_height)
        lines = self._split_into_lines(text, max_chars=48)
        line_height = int(45 * font_scale)

        # Calculate bounding box
        total_text_height = len(lines) * line_height
        bg_width = int(frame_width * 0.8)
        bg_height = total_text_height + self.padding_y * 2

        x = (frame_width - bg_width) // 2
        y = frame_height - bg_height - 100

        # Clamp background to frame
        x = max(20, x)
        y = max(50, min(y, frame_height - bg_height - 20))

        # Create glassy background
        overlay = frame.copy()
        cv2.rectangle(
            overlay, (x, y), (x + bg_width, y + bg_height),
            (0, 0, 0), -1
        )
        frame = cv2.addWeighted(overlay, self.transparency, frame, 1 - self.transparency, 0)

        # Add border and corner accents
        self._add_borders_and_corners(frame, x, y, bg_width, bg_height)

        # Render each line with shadow + accent words
        start_y = y + self.padding_y + int(line_height * 0.8)
        for i, line in enumerate(lines):
            line_y = start_y + i * line_height
            self._draw_line_with_accents(
                frame, line, x + self.padding_x, line_y, font_scale, thickness, bg_width - self.padding_x * 2
            )

        return frame

    # -----------------------------------------
    # Internal helpers
    # -----------------------------------------
    def _calculate_font_scale(self, text: str, frame_width: int) -> float:
        base_scale = self.base_font_scale
        if len(text) > 100:
            return base_scale * 0.7
        elif len(text) > 60:
            return base_scale * 0.85
        elif len(text) < 20:
            return base_scale * 1.3
        return base_scale

    def _calculate_thickness(self, frame_height: int) -> int:
        """Dynamic thickness based on resolution."""
        if frame_height > 1080:
            return self.base_thickness + 1
        elif frame_height < 720:
            return self.base_thickness - 1
        return self.base_thickness

    def _split_into_lines(self, text: str, max_chars: int = 48) -> List[str]:
        """Split long text into lines without breaking words."""
        words = text.split()
        lines = []
        current = ""

        for word in words:
            test = (current + " " + word).strip()
            if len(test) <= max_chars:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)

        # Hard cap lines to prevent overflow
        if len(lines) > self.max_lines:
            lines = lines[:self.max_lines - 1] + [' '.join(words[len(' '.join(lines[:-1])).split():])]

        return lines

    def _add_borders_and_corners(self, frame, x, y, w, h):
        """Draws border and small corner highlights for elegance."""
        cv2.rectangle(frame, (x, y), (x + w, y + h), self.border_color, 3)

        c = self.border_color
        cs = 16  # corner size

        # Corners (small accent rectangles)
        for (cx, cy) in [
            (x, y), (x + w - cs, y),
            (x, y + h - cs), (x + w - cs, y + h - cs)
        ]:
            cv2.rectangle(frame, (cx, cy), (cx + 3, cy + cs), c, -1)
            cv2.rectangle(frame, (cx, cy), (cx + cs, cy + 3), c, -1)

    def _draw_line_with_accents(
        self, frame, line: str, x: int, y: int,
        font_scale: float, thickness: int, max_width: int
    ):
        """Draw a single line with accent highlighting for medical terms."""
        words = line.split()
        current_x = x

        for word in words:
            w_clean = word.lower().strip('.,!?;:')
            size = cv2.getTextSize(word, self.font, font_scale, thickness)[0]
            color = self.accent_color if w_clean in self.medical_terms else self.main_color

            # Shadow
            cv2.putText(frame, word, (current_x + 2, y + 2), self.font, font_scale, self.shadow_color, thickness + 2)

            # Main word
            cv2.putText(frame, word, (current_x, y), self.font, font_scale, color, thickness)

            current_x += size[0] + cv2.getTextSize(" ", self.font, font_scale, thickness)[0][0]
            if current_x > x + max_width:
                break  # Prevent overflow
