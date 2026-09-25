def score_stock_image(title: str, description: str, topic: str) -> int:
    score = 0
    t = topic.lower()

    if t in (title or "").lower():
        score += 4

    if t in (description or "").lower():
        score += 3

    if any(x in (title or "").lower() for x in ["medical", "health", "anatomy"]):
        score += 2

    if any(x in (title or "").lower() for x in ["random", "abstract", "background"]):
        score -= 3

    return score