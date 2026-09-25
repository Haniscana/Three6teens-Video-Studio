class ColdOpenInjector:
    def generate_candidates(self, topic: str, tone: str) -> list[str]:
        """Return hook candidate strings — never modify the script."""
        return [
            f"This is where most people get {topic} wrong.",
            f"Nobody tells you this about {topic}.",
            f"What if everything you know about {topic} is backwards?",
        ]