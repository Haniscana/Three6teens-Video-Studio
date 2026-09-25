# services/video/scene_generator.py
"""
🎬 BATTLE-READY ENHANCED SCENE GENERATOR
Production scene generation with multiple rendering backends
"""

import asyncio
import logging
import os
import random
import tempfile
import json
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import subprocess
from datetime import datetime

logger = logging.getLogger(__name__)


# services/video/scene_generator.py




class SceneGenerator:
    """Production scene generator with medical themes and dynamic rendering"""

    def __init__(self, config, workspace=None):
        self.config = config

        self.asset_paths = getattr(config, 'asset_paths', {})
        self.temp_dir = (
            workspace.get_temp_dir()
            if workspace
            else Path(tempfile.gettempdir()) / "scene_generator"
        )
        self.temp_dir.mkdir(exist_ok=True)

        # Enhanced medical configurations
        self.medical_configs = {
            "cardiac": {
                "primary_color": "#FF6464",
                "secondary_color": "#FFC8C8",
                "animation": "heartbeat",
                "elements": ["ecg_wave", "blood_flow", "pulse"],
                "intensity": 0.8
            },
            "neurology": {
                "primary_color": "#6496FF",
                "secondary_color": "#C8DCFF",
                "animation": "neural_network",
                "elements": ["neurons", "synapses", "brain_waves"],
                "intensity": 0.7
            },
            "respiratory": {
                "primary_color": "#64DCDC",
                "secondary_color": "#C8F0F0",
                "animation": "breathing",
                "elements": ["lung_expansion", "oxygen_flow", "air_pathways"],
                "intensity": 0.6
            },
            "general_medical": {
                "primary_color": "#9696C8",
                "secondary_color": "#DCDCF0",
                "animation": "cellular",
                "elements": ["dna_strands", "molecules", "cellular_flow"],
                "intensity": 0.5
            }
        }

        async def generate_scene(self, duration: float, topic: str, style: str = "dynamic") -> str:
            """Generate scene - main interface method"""
            # Your implementation...



    async def generate_scene(self,
                             duration: float,
                             topic: str,
                             style: str = "dynamic",
                             resolution: str = "1920x1080") -> str:
        """Generate enhanced video scene with medical themes"""

        logger.info(f"🎬 Generating {style} scene: {topic} ({duration}s)")

        try:
            # Determine medical theme
            medical_theme = self._detect_medical_theme(topic)

            if style == "dynamic":
                return await self._generate_dynamic_medical_scene(duration, topic, medical_theme, resolution)
            elif style == "text_based":
                return await self._generate_text_scene(duration, topic, medical_theme, resolution)
            elif style == "image_based":
                return await self._generate_image_scene(duration, topic, medical_theme, resolution)
            else:
                return await self._generate_color_scene(duration, topic, medical_theme, resolution)

        except Exception as e:
            logger.error(f"💥 Scene generation failed: {e}")
            return await self._generate_fallback_scene(duration, resolution)

    def _detect_medical_theme(self, topic: str) -> str:
        """Detect appropriate medical theme based on topic"""
        topic_lower = topic.lower()

        medical_keywords = {
            "cardiac": ["heart", "cardiac", "cardiovascular", "ecg", "ekg", "pulse", "blood pressure", "artery"],
            "neurology": ["brain", "neurology", "neural", "nervous system", "cognitive", "memory", "neuron"],
            "respiratory": ["lung", "respiratory", "breathing", "asthma", "copd", "oxygen", "respiration"],
            "general_medical": ["medical", "health", "doctor", "hospital", "medicine", "patient", "clinical"]
        }

        for theme, keywords in medical_keywords.items():
            if any(keyword in topic_lower for keyword in keywords):
                return theme

        return "general_medical"

    async def _generate_dynamic_medical_scene(self, duration: float, topic: str,
                                              medical_theme: str, resolution: str) -> str:
        """Generate dynamic medical-themed scene with animations"""
        output_path = self.temp_dir / f"dynamic_medical_{medical_theme}_{hash(topic)}_{int(duration)}.mp4"

        config = self.medical_configs[medical_theme]

        # Create complex filter with medical animations
        filter_complex = self._create_medical_filter(duration, medical_theme, topic)

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi',
            '-i', f'color=c={config["primary_color"][1:]}:s={resolution}:r=30:d={duration}',
            '-vf', filter_complex,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
            '-preset', 'medium',
            '-crf', '23',
            str(output_path)
        ]

        await self._run_ffmpeg(cmd)
        logger.info(f"✅ Generated dynamic medical scene: {medical_theme}")
        return str(output_path)

    async def _generate_text_scene(self, duration: float, topic: str,
                                   medical_theme: str, resolution: str) -> str:
        """Generate text-based scene with medical styling"""
        output_path = self.temp_dir / f"text_medical_{medical_theme}_{hash(topic)}_{int(duration)}.mp4"

        config = self.medical_configs[medical_theme]
        safe_topic = topic.replace("'", "'\\''")

        # Enhanced text styling with medical theme
        drawtext_filter = (
            f"drawtext=text='{safe_topic}':fontcolor=white:fontsize=64:"
            f"fontfile=/Windows/Fonts/arial.ttf:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:"
            f"box=1:boxcolor={config['primary_color']}@0.7:boxborderw=10,"
            f"drawtext=text='Medical Education':fontcolor=white:fontsize=36:"
            f"x=(w-text_w)/2:y=(h-text_h)/2+80:"
            f"box=1:boxcolor={config['secondary_color']}@0.5:boxborderw=5"
        )

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi',
            '-i', f'color=c={config["secondary_color"][1:]}:s={resolution}:r=30:d={duration}',
            '-vf', drawtext_filter,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
            str(output_path)
        ]

        await self._run_ffmpeg(cmd)
        return str(output_path)

    async def _generate_image_scene(self, duration: float, topic: str,
                                    medical_theme: str, resolution: str) -> str:
        """Generate scene from medical images with animations"""
        image_assets = self._get_medical_images(medical_theme)

        if image_assets:
            selected_image = random.choice(image_assets)
            return await self._create_medical_video_from_image(
                selected_image, duration, medical_theme, resolution
            )
        else:
            return await self._generate_dynamic_medical_scene(duration, topic, medical_theme, resolution)

    async def _generate_color_scene(self, duration: float, topic: str,
                                    medical_theme: str, resolution: str) -> str:
        """Generate color background scene with medical theme"""
        config = self.medical_configs[medical_theme]

        output_path = self.temp_dir / f"color_medical_{medical_theme}_{int(duration)}.mp4"

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi',
            '-i', f'color=c={config["primary_color"][1:]}:s={resolution}:r=30:d={duration}',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
            str(output_path)
        ]

        await self._run_ffmpeg(cmd)
        return str(output_path)

    def _create_medical_filter(self, duration: float, medical_theme: str, topic: str) -> str:
        """Create advanced medical-themed filter"""
        config = self.medical_configs[medical_theme]

        base_filters = [
            "scale=1920:1080",
            self._get_medical_animation(medical_theme, duration),
            self._add_medical_overlay(medical_theme),
            self._add_topic_text(topic, config["primary_color"])
        ]

        return ",".join([f for f in base_filters if f])

    def _get_medical_animation(self, medical_theme: str, duration: float) -> str:
        """Get medical-specific animation filter"""
        animations = {
            "cardiac": "zoompan=z='min(zoom+0.002,1.4)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080",
            "neurology": "zoompan=z='if(lte(zoom,1.0),1.005,1.0)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
            "respiratory": "zoompan=z='1+0.1*sin(2*PI*t/4)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
            "general_medical": "zoompan=z='min(zoom+0.001,1.2)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        }
        return animations.get(medical_theme, animations["general_medical"])

    def _add_medical_overlay(self, medical_theme: str) -> str:
        """Add medical-themed overlay elements"""
        # This would typically use actual overlay images
        # For now, using simple drawtext for demonstration
        symbols = {
            "cardiac": "drawtext=text='❤':fontcolor=white@0.3:fontsize=120:x=100:y=100",
            "neurology": "drawtext=text='🧠':fontcolor=white@0.3:fontsize=120:x=100:y=100",
            "respiratory": "drawtext=text='🫁':fontcolor=white@0.3:fontsize=120:x=100:y=100",
            "general_medical": "drawtext=text='⚕':fontcolor=white@0.3:fontsize=120:x=100:y=100"
        }
        return symbols.get(medical_theme, "")

    def _add_topic_text(self, topic: str, color: str) -> str:
        """Add topic text overlay"""
        safe_topic = topic.replace("'", "'\\''")[:30]  # Limit length
        return f"drawtext=text='{safe_topic}':fontcolor=white:fontsize=32:x=50:y=50:box=1:boxcolor={color}@0.5"

    def _get_medical_images(self, medical_theme: str) -> List[str]:
        """Get available medical-themed images"""
        bg_path = self.asset_paths.get('background_images', Path.cwd() / "assets" / "backgrounds")
        if not bg_path.exists():
            return []

        # Look for theme-specific images
        theme_patterns = {
            "cardiac": ["*heart*", "*cardiac*", "*blood*"],
            "neurology": ["*brain*", "*neural*", "*nervous*"],
            "respiratory": ["*lung*", "*breath*", "*respiratory*"],
            "general_medical": ["*medical*", "*science*", "*health*"]
        }

        patterns = theme_patterns.get(medical_theme, ["*.jpg", "*.png", "*.jpeg"])
        images = []
        for pattern in patterns:
            images.extend(list(bg_path.glob(pattern)))

        return [str(img) for img in images if img.exists()]

    async def _create_medical_video_from_image(self, image_path: str, duration: float,
                                               medical_theme: str, resolution: str) -> str:
        """Create video from medical image with theme-appropriate animations"""
        output_path = self.temp_dir / f"medical_image_{hash(image_path)}_{int(duration)}.mp4"

        config = self.medical_configs[medical_theme]

        # Enhanced zoom/pan with medical theme
        zoom_config = {
            "cardiac": "zoompan=z='min(zoom+0.0015,1.5)':d=1",
            "neurology": "zoompan=z='1+0.05*sin(2*PI*t/6)':d=1",
            "respiratory": "zoompan=z='1+0.1*sin(2*PI*t/4)':d=1",
            "general_medical": "zoompan=z='min(zoom+0.001,1.3)':d=1"
        }

        zoom_filter = zoom_config.get(medical_theme, zoom_config["general_medical"])

        filter_complex = (
            f"scale={resolution}:force_original_aspect_ratio=disable,"
            f"crop={resolution},"
            f"{zoom_filter}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={resolution}"
        )

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-loop', '1',
            '-i', image_path,
            '-t', str(duration),
            '-vf', filter_complex,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
            '-preset', 'medium',
            str(output_path)
        ]

        await self._run_ffmpeg(cmd)
        return str(output_path)

    async def _generate_fallback_scene(self, duration: float, resolution: str) -> str:
        """Generate reliable fallback scene"""
        return await self._generate_color_scene(duration, "fallback", "general_medical", resolution)

    async def _run_ffmpeg(self, cmd: List[str]) -> bool:
        """Run FFmpeg command with error handling"""
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.error(f"FFmpeg error: {stderr.decode()}")
                return False
            return True
        except Exception as e:
            logger.error(f"FFmpeg execution failed: {e}")
            return False

    def get_medical_themes(self) -> Dict[str, Any]:
        """Get available medical themes for UI"""
        return {
            "themes": {
                theme: {
                    "name": theme.replace('_', ' ').title(),
                    "colors": {
                        "primary": config["primary_color"],
                        "secondary": config["secondary_color"]
                    },
                    "animation": config["animation"],
                    "suitable_topics": self._get_theme_topics(theme)
                }
                for theme, config in self.medical_configs.items()
            }
        }

    def _get_theme_topics(self, theme: str) -> List[str]:
        """Get suitable topics for each medical theme"""
        topics = {
            "cardiac": ["Heart Health", "Cardiovascular System", "Blood Pressure", "ECG Interpretation"],
            "neurology": ["Brain Function", "Nervous System", "Cognitive Health", "Neural Pathways"],
            "respiratory": ["Lung Health", "Breathing Techniques", "Oxygen Therapy", "Respiratory Diseases"],
            "general_medical": ["Medical Procedures", "Health Education", "Treatment Options", "Healthcare"]
        }
        return topics.get(theme, ["Medical Education"])