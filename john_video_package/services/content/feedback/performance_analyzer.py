class PerformanceAnalyzer:
    def analyze(self, metrics: dict) -> dict:
        insights = {}

        ctr = metrics["ctr"]
        retention = metrics["retention"]

        if ctr < 4:
            insights["hook_problem"] = True
        if retention < 40:
            insights["retention_problem"] = True
        if ctr > 8:
            insights["strong_hook"] = True
        if retention > 60:
            insights["strong_retention"] = True

        return insights