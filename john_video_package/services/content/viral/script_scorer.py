class ScriptScorer:
    def score(self, script: str) -> dict:
        score = 0

        first_line = script.split("\n")[0].lower()

        if any(w in first_line for w in ["you", "what if", "wait", "but"]):
            score += 25

        if "?" in script:
            score += 15

        emotional_words = ["risk", "hidden", "truth", "mistake", "danger"]
        if any(w in script.lower() for w in emotional_words):
            score += 15

        word_count = len(script.split())
        if 250 < word_count < 900:
            score += 20

        return {"score": score}