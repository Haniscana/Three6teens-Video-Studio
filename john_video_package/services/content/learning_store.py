import json
import os

class LearningStore:
    def __init__(self, path="learning_data.json", workspace=None):
        self.path = (
            str(workspace.get_logs_dir() / "learning_data.json")
            if workspace
            else path
        )
        self.data = self._load()

    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, "r") as f:
                return json.load(f)
        return []

    def save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    def add(self, entry: dict):
        self.data.append(entry)
        self.save()