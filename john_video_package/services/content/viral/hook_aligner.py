class HookAligner:
    def align(self, script: str, thumbnail_hook: str):
        if not thumbnail_hook:
            return script

        lines = script.split("\n")
        lines[0] = thumbnail_hook.capitalize()
        return "\n".join(lines)