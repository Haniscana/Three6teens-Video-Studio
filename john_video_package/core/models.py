from dataclasses import dataclass
from typing import Optional, List, Dict, Any
from enum import Enum


class VoiceOption(str, Enum):
    CHRISTOPHER = "Christopher"
    RYAN = "Ryan"
    CONNOR = "Connor"
    GUY = "Guy"
    DAVIS = "Davis"
    ANDREW = "Andrew"
    ERIC = "Eric"
    JENNIFER = "Jennifer"
    LIBBY = "Libby"
    ARIA = "Aria"
    SONIA = "Sonia"
    WILLIAM = "William"

    # Legacy aliases retained for backward compatibility.
    EMMA = "Emma"
    BRIAN = "Brian"
    AMY = "Amy"
    JOANNA = "Joanna"


class VideoStyle(str, Enum):
    EDUCATIONAL = "educational"
    CONVERSATIONAL = "conversational"
    TECHNICAL = "technical"
    STORYTELLING = "storytelling"
    PERSUASIVE = "persuasive"


@dataclass
class VideoConfig:
    def __init__(
        self,
        output_folder: str = "output",
        temp_folder: str = "temp",
        log_level: str = "INFO",
        max_video_duration: int = 300,
        video_resolution: str = "1920x1080",
        audio_bitrate: str = "192k",
        video_bitrate: str = "5000k"
    ):
        self.output_folder = output_folder
        self.temp_folder = temp_folder
        self.log_level = log_level
        self.max_video_duration = max_video_duration
        self.video_resolution = video_resolution
        self.audio_bitrate = audio_bitrate
        self.video_bitrate = video_bitrate
    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary"""
        return {
            'output_folder': self.output_folder,
            'style': self.style.value,
            'voice': self.voice.value,
            'background_music': self.background_music,
            'temp_dir': self.temp_dir,
            'video_resolution': f"{self.video_width}x{self.video_height}",
            'frame_rate': self.frame_rate,
            'audio_bitrate': self.audio_bitrate,
            'video_quality': self.video_quality
        }


@dataclass
class VideoRequest:
    """Single video creation request"""
    topic: str
    style: VideoStyle = VideoStyle.EDUCATIONAL
    voice: VoiceOption = VoiceOption.CHRISTOPHER
    duration: str = "2-3 minutes"
    custom_instructions: Optional[str] = None
    modify_script: Optional[str] = None
    upload: bool = False


@dataclass
class BatchRequest:
    """Batch video processing request"""
    videos: List[VideoRequest]
    parallel_processing: bool = False
    notify_completion: bool = False