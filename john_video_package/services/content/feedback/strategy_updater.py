class StrategyUpdater:
    def update(self, insights: dict) -> dict:
        strategy = {}

        if insights.get("hook_problem"):
            strategy["boost_curiosity"] = True

        if insights.get("retention_problem"):
            strategy["increase_interrupts"] = True

        if insights.get("strong_hook"):
            strategy["preserve_style"] = True

        return strategy