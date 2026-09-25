class BestScriptSelector:
    def __init__(self, scorer):
        self.scorer = scorer

    def select(self, variants):
        best_script = None
        best_score = -1

        for script in variants:
            result = self.scorer.score(script)
            if result["score"] > best_score:
                best_score = result["score"]
                best_script = script

        return best_script, best_score