import cv2
import time
from collections import defaultdict


class PreviewPlayer:
    def __init__(self, assets, width=640, height=360):
        self.assets = assets
        self.index = 0
        self.playing = True
        self.width = width
        self.height = height

        # performance tuning
        self.frame_skip = 8
        self.max_preview_seconds = 3

        # tracking
        self.asset_counts = defaultdict(int)

    def _overlay(self, frame, asset):
        asset_id = asset.get("id", asset.get("name", "unknown"))
        self.asset_counts[asset_id] += 1

        text1 = f"[{self.index+1}/{len(self.assets)}]"
        text2 = f"{asset.get('name', 'unknown')} | score: {asset.get('score', 0):.2f}"
        text3 = f"uses: {self.asset_counts[asset_id]}"

        cv2.putText(frame, text1, (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
        cv2.putText(frame, text2, (10, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1)
        cv2.putText(frame, text3, (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,200,255), 1)

        return frame

    def _play_video(self, asset):
        cap = cv2.VideoCapture(asset["path"])
        start_time = time.time()
        frame_count = 0

        while cap.isOpened():
            if not self.playing:
                key = cv2.waitKey(100)
                self._handle_key(key)
                continue

            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1
            if frame_count % self.frame_skip != 0:
                continue

            frame = cv2.resize(frame, (self.width, self.height))
            frame = self._overlay(frame, asset)

            cv2.imshow("Preview", frame)

            key = cv2.waitKey(30)
            if self._handle_key(key):
                break

            if time.time() - start_time > self.max_preview_seconds:
                break

        cap.release()

    def _play_image(self, asset):
        img = cv2.imread(asset["path"])
        if img is None:
            return

        img = cv2.resize(img, (self.width, self.height))
        img = self._overlay(img, asset)

        start_time = time.time()

        while True:
            if self.playing:
                cv2.imshow("Preview", img)

            key = cv2.waitKey(100)
            if self._handle_key(key):
                break

            if time.time() - start_time > asset.get("duration", 2):
                break

    def _handle_key(self, key):
        if key == ord('q'):
            exit()

        elif key == 32:  # SPACE
            self.playing = not self.playing

        elif key == 83:  # RIGHT
            self.index += 1
            return True

        elif key == 81:  # LEFT
            self.index = max(0, self.index - 1)
            return True

        elif key == 82:  # UP
            self.index = min(len(self.assets) - 1, self.index + 3)
            return True

        elif key == 84:  # DOWN
            self.index = max(0, self.index - 3)
            return True

        return False

    def play(self):
        while self.index < len(self.assets):
            asset = self.assets[self.index]

            if asset["type"] == "video":
                self._play_video(asset)
            else:
                self._play_image(asset)

            self.index += 1

        cv2.destroyAllWindows()