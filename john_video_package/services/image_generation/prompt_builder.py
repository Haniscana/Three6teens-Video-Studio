def build_thumbnail_prompts(topic: str, style: dict):
    base = f"{topic}, high quality, ultra detailed"

    prompts = []

    # Variant 1 (safe medical)
    prompts.append(base + ", clean medical illustration, professional, high clarity")

    # Variant 2 (CTR hybrid)
    prompts.append(base + ", dramatic lighting, high contrast, youtube thumbnail style")

    # Variant 3 (curiosity)
    prompts.append(base + ", mysterious, cinematic lighting, dark background")

    return prompts


def build_anatomy_prompt(scene_text: str):
    return f"{scene_text}, anatomical diagram, labeled, clean medical illustration, white background"