import requests
import base64
import os
from typing import Optional


class AIImageGenerator:
    def __init__(self, mode="local"):
        self.mode = mode  # "local" or "api"

        # Local Stable Diffusion endpoint (Automatic1111 or Fooocus API)
        self.local_url = "http://127.0.0.1:7860/sdapi/v1/txt2img"

        # Optional fallback API
        self.api_key = os.getenv("LEONARDO_API_KEY")

    def generate(self, prompt: str, output_path: str) -> Optional[str]:
        if self.mode == "local":
            return self._generate_local(prompt, output_path)
        else:
            return self._generate_api(prompt, output_path)

    def _generate_local(self, prompt, output_path):
        try:
            payload = {
                "prompt": prompt,
                "steps": 20,
                "width": 1024,
                "height": 1024
            }

            response = requests.post(self.local_url, json=payload)
            result = response.json()

            image_base64 = result["images"][0]
            image_bytes = base64.b64decode(image_base64)

            with open(output_path, "wb") as f:
                f.write(image_bytes)

            return output_path

        except Exception as e:
            print("Local generation failed:", e)
            return None

    def _generate_api(self, prompt, output_path):
        # Placeholder for Leonardo or other APIs
        print("API fallback not implemented yet")
        return None