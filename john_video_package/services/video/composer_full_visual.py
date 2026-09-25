# composer_full_visual.py
import os
import cv2
import numpy as np
import logging
from pathlib import Path
from pydub import AudioSegment
import asyncio
import math

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class VideoComposer:
    def __init__(self, config=None):
        self.config = config or {}
        self.width = int(self.config.get("width", 1920))
        self.height = int(self.config.get("height", 1080))
        self.fps = int(self.config.get("fps", 30))
        self.current_topic = self.config.get("topic", "Medical Education")

        self._background_images_cache = []
        self._current_bg_index = 0
        self._last_bg_change = 0
        self._first_frame_saved = False

        Path("temp").mkdir(exist_ok=True)
        Path("assets/backgrounds").mkdir(exist_ok=True)
        Path("output").mkdir(exist_ok=True)
        Path("assets/avatar").mkdir(exist_ok=True)  # optional avatar PNG

        # load avatar if exists
        avatar_files = list(Path("assets/avatar").glob("*.png"))
        self.avatar = cv2.imread(str(avatar_files[0]), cv2.IMREAD_UNCHANGED) if avatar_files else None

    async def create_video(self, audio_file, subtitle_file, output_file):
        if not os.path.exists(audio_file) or not os.path.exists(subtitle_file):
            raise FileNotFoundError("Missing audio or subtitle file!")

        duration = await self._get_audio_duration(audio_file)
        self._background_images_cache = await self._load_asset_backgrounds(self.width, self.height, 12)
        if not self._background_images_cache:
            self._background_images_cache = self._create_emergency_backgrounds()

        try:
            return await self._compose_full_video(audio_file, subtitle_file, output_file, duration)
        except Exception as e:
            logger.error("💥 Video creation failed: %s", e)
            return await self._create_emergency_video_fallback(audio_file, output_file, duration)

    # -------------------------
    # Background and emergency
    # -------------------------
    async def _load_asset_backgrounds(self, width, height, count):
        images = []
        assets_dir = Path("assets/backgrounds")
        for ext in ["*.jpg", "*.jpeg", "*.png", "*.bmp", "*.webp"]:
            images.extend(sorted(assets_dir.glob(ext)))
        for img_path in images[:count]:
            try:
                img = cv2.imread(str(img_path))
                if img is None: continue
                if len(img.shape) == 2: img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                elif img.shape[2] == 4: img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                images.append(self._resize_image(img, width, height))
            except Exception as e:
                logger.warning("⚠️ Failed to load %s: %s", img_path, e)
        return images

    def _create_emergency_backgrounds(self):
        bg_list = []
        colors = [((60, 80, 120), "Deep Blue"), ((80, 120, 80), "Medical Green"), ((120, 80, 100), "Purple")]
        for color, name in colors:
            bg = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            for y in range(self.height):
                factor = y / max(1, self.height - 1)
                r = int(color[0] * (1 - factor) + color[0] * 0.5 * factor)
                g = int(color[1] * (1 - factor) + color[1] * 0.6 * factor)
                b = int(color[2] * (1 - factor) + color[2] * 0.7 * factor)
                bg[y, :] = [b, g, r]
            cv2.putText(bg, "EASY MEDICS DAILY", (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (255, 255, 255), 6, cv2.LINE_AA)
            cv2.putText(bg, name, (40, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (240, 240, 240), 2, cv2.LINE_AA)
            bg_list.append(bg)
        return bg_list

    # -------------------------
    # Video composition
    # -------------------------
    async def _compose_full_video(self, audio_file, subtitle_file, output_file, duration):
        temp_video = output_file.replace(".mp4", "_temp.mp4")
        writer = cv2.VideoWriter(temp_video, cv2.VideoWriter_fourcc(*'mp4v'), self.fps, (self.width, self.height))
        if not writer.isOpened(): raise RuntimeError("VideoWriter init failed")

        subtitles = await self._parse_subtitles(subtitle_file)
        total_frames = max(1, int(duration * self.fps))

        for frame_num in range(total_frames):
            current_time = frame_num / self.fps
            frame = self._get_background_for_frame(frame_num)
            overlay = self._generate_overlay(frame_num)
            frame = cv2.addWeighted(frame, 0.65, overlay, 0.35, 0)
            sub_text = self._get_current_subtitle(subtitles, current_time)
            if sub_text: frame = self._add_large_animated_subtitle(frame, sub_text, frame_num)
            frame = self._add_main_title(frame, frame_num, total_frames)
            frame = self._add_progress_indicator(frame, current_time, duration)
            frame = self._add_watermark(frame)
            writer.write(frame)

        writer.release()
        await self._merge_audio_video(temp_video, audio_file, output_file)
        try: os.remove(temp_video)
        except: pass
        return output_file

    # -------------------------
    # Overlay: particles + avatar
    # -------------------------
    def _generate_overlay(self, frame_num, num_particles=25):
        overlay = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        for i in range(num_particles):
            angle = (frame_num / 10.0 + i * math.pi / num_particles)
            radius = int(5 + 3 * math.sin(angle))
            x = int(self.width // 2 + 200 * math.sin(angle + i))
            y = int(self.height // 2 + 120 * math.cos(angle + i / 2))
            cv2.circle(overlay, (x, y), radius, (50, 200, 255), -1)

        avatar_size = 120
        avatar_x = int(self.width // 2 + 100 * math.sin(frame_num / 30))
        avatar_y = int(self.height // 2 + 50 * math.cos(frame_num / 25))
        if self.avatar is not None:
            try:
                avatar_resized = cv2.resize(self.avatar, (avatar_size*2, avatar_size*2))
                alpha = avatar_resized[:, :, 3] / 255.0
                for c in range(3):
                    y1, y2 = max(0, avatar_y - avatar_size), min(self.height, avatar_y + avatar_size)
                    x1, x2 = max(0, avatar_x - avatar_size), min(self.width, avatar_x + avatar_size)
                    overlay[y1:y2, x1:x2, c] = (alpha[:y2-y1, :x2-x1] * avatar_resized[:y2-y1, :x2-x1, c] +
                                                (1-alpha[:y2-y1, :x2-x1]) * overlay[y1:y2, x1:x2, c])
            except:  # fallback circle
                cv2.circle(overlay, (avatar_x, avatar_y), avatar_size, (255, 200, 200), -1)
                cv2.circle(overlay, (avatar_x, avatar_y), avatar_size, (200, 0, 255), 4)
        else:
            cv2.circle(overlay, (avatar_x, avatar_y), avatar_size, (255, 200, 200), -1)
            cv2.circle(overlay, (avatar_x, avatar_y), avatar_size, (200, 0, 255), 4)

        glow_alpha = 0.25 + 0.05 * math.sin(frame_num / 5)
        overlay = cv2.addWeighted(overlay, glow_alpha, overlay, 0, 0)
        return overlay

    # -------------------------
    # Utilities: subtitles, audio, progress, watermark
    # -------------------------
    async def _parse_subtitles(self, subtitle_file):
        subs = []
        try:
            with open(subtitle_file, 'r', encoding='utf-8') as f:
                content = f.read().replace('\r\n', '\n').replace('\r','\n')
            blocks = [b.strip() for b in content.split('\n\n') if b.strip()]
            for block in blocks:
                lines = [l for l in block.split('\n') if l.strip()]
                if len(lines) < 2: continue
                time_line = lines[0] if '-->' in lines[0] else lines[1]
                text_lines = lines[1:] if '-->' in lines[0] else lines[2:]
                start_s, end_s = time_line.split('-->')
                subs.append((self._parse_time_string(start_s.strip()), self._parse_time_string(end_s.strip()),
                             ' '.join(text_lines).strip()))
        except Exception as e:
            logger.warning("⚠️ subtitle parse failed: %s", e)
        return subs

    def _get_current_subtitle(self, subs, t):
        for s,e,text in subs:
            if s <= t <= e: return text
        return None

    def _parse_time_string(self, s):
        try:
            ts = s.replace(',', '.').strip()
            h,m,sec = ts.split(':')
            return float(h)*3600 + float(m)*60 + float(sec)
        except: return 0.0

    async def _get_audio_duration(self, audio_file):
        try:
            seg = AudioSegment.from_file(audio_file)
            return len(seg)/1000.0
        except: return 60.0

    async def _merge_audio_video(self, video_file, audio_file, output_file):
        cmd = [
            'ffmpeg','-y','-hide_banner','-loglevel','error',
            '-i', video_file,'-i',audio_file,
            '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',output_file
        ]
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        await proc.communicate()

    async def _create_emergency_video_fallback(self, audio_file, output_file, duration):
        fallback_video = output_file.replace(".mp4","_fallback.mp4")
        cmd = [
            "ffmpeg","-y","-hide_banner","-loglevel","error",
            "-f","lavfi","-i",f"color=c=black:s={self.width}x{self.height}:d={int(duration)}",
            "-i",audio_file,
            "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",fallback_video
        ]
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        await proc.communicate()
        return fallback_video

    def _resize_image(self, img, w,h):
        return cv2.resize(img,(w,h))

    def _get_background_for_frame(self, frame_num):
        if self._background_images_cache:
            return self._background_images_cache[self._current_bg_index % len(self._background_images_cache)].copy()
        return np.zeros((self.height, self.width,3),dtype=np.uint8)

    def _add_large_animated_subtitle(self, frame, text, frame_num):
        if not text.strip(): return frame
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, text, (50,self.height-100), font,1.5,(200,240,255),2,cv2.LINE_AA)
        return frame

    def _add_main_title(self, frame, frame_num, total_frames, title="Easy Medics Daily"):
        h,w = frame.shape[:2]
        fade_in_end = max(1,int(total_frames*0.15))
        fade_out_start = int(total_frames*0.85)
        alpha = 1.0
        if frame_num<fade_in_end: alpha = frame_num/fade_in_end
        elif frame_num>fade_out_start: alpha = 1-(frame_num-fade_out_start)/max(1,total_frames-fade_out_start)
        overlay = frame.copy()
        font=cv2.FONT_HERSHEY_DUPLEX
        font_scale = max(0.5,(h/720)*2.0)
        thickness = max(2,int((h/720)*3))
        text_size = cv2.getTextSize(title,font,font_scale,thickness)[0]
        text_x = max(0,(w-text_size[0])//2)
        text_y = int(h*0.15)+text_size[1]
        cv2.putText(overlay,title,(text_x,text_y),font,font_scale,(255,255,255),thickness,cv2.LINE_AA)
        frame = cv2.addWeighted(frame,1-alpha,overlay,alpha,0)
        return frame

    def _add_progress_indicator(self, frame, current_time, duration):
        h,w = frame.shape[:2]
        progress = np.clip(current_time/max(1e-6,duration),0,1.0)
        cv2.rectangle(frame,(40,h-40),(w-40,h-30),(50,50,50),-1)
        cv2.rectangle(frame,(40,h-40),(40+int((w-80)*progress),h-30),(0,180,255),-1)
        return frame

    def _add_watermark(self, frame, text="Easy Medics"):
        h,w = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        alpha=0.25
        overlay = frame.copy()
        text_size = cv2.getTextSize(text,font,font_scale,thickness)[0]
        cv2.putText(overlay,text,(w-text_size[0]-30,h-30),font,font_scale,(255,255,255),thickness,cv2.LINE_AA)
        frame = cv2.addWeighted(frame,1-alpha,overlay,alpha,0)
        return frame

# -------------------------
# Standalone runner
# -------------------------
async def main():
    input_dir = Path("input")
    audio_file = next(input_dir.glob("*.mp3"), None)
    subtitle_file = next(input_dir.glob("*.srt"), None)

    if not audio_file or not subtitle_file:
        logger.error("❌ Place one .mp3 audio file and one .srt subtitle file in 'input/' folder")
        return

    output_file = Path("output/final_video.mp4")
    composer = VideoComposer()
    final_video = await composer.create_video(str(audio_file), str(subtitle_file), str(output_file))
    logger.info("✅ Video created at: %s", final_video)


if __name__=="__main__":
    asyncio.run(main())
