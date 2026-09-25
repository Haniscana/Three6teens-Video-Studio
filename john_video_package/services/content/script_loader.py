# services/content/script_loader.py
"""
BATTLE-READY SCRIPT LOADER
Production script management with file-based loading from /scripts folder
"""

import logging
import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
import glob

logger = logging.getLogger(__name__)


class ScriptLoader:
    """Production script loader with intelligent file discovery"""

    def __init__(self, config):
        self.config = config
        self.scripts_path = Path.cwd() / "scripts"
        self.scripts_path.mkdir(exist_ok=True)
        self.loaded_scripts = {}

    async def load_script(self,
                          topic: str,
                          style: str = "educational",
                          duration: str = "2-3 minutes",
                          script_file: Optional[str] = None,
                          custom_instructions: Optional[str] = None) -> Dict[str, Any]:
        """Load script with intelligent file discovery"""

        script_content = ""
        source = "fallback"

        # Priority 1: Use explicitly provided script file
        if script_file and os.path.exists(script_file):
            script_content = self._load_specific_file(script_file)
            source = f"explicit:{Path(script_file).name}"

        # Priority 2: Auto-discover from scripts folder
        if not script_content:
            script_content, discovered_file = self._discover_script(topic)
            if script_content:
                source = f"discovered:{discovered_file}"

        # Priority 3: Generate fallback
        if not script_content:
            script_content = self._generate_fallback_script(topic, duration, style)
            source = "fallback_generated"
            logger.warning(f"⚠️ No script found for '{topic}', using fallback")

        return {
            "content": script_content,
            "topic": topic,
            "style": style,
            "duration_target": duration,
            "source": source,
            "word_count": len(script_content.split()),
            "char_count": len(script_content)
        }

    def _load_specific_file(self, file_path: str) -> Optional[str]:
        """Load specific script file with encoding fallbacks"""
        try:
            encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read().strip()
                    logger.info(f"✅ Loaded script: {Path(file_path).name}")
                    return content
                except UnicodeDecodeError:
                    continue
        except Exception as e:
            logger.error(f"❌ Failed to load {file_path}: {e}")

        return None

    def _discover_script(self, topic: str) -> tuple[Optional[str], Optional[str]]:
        """Intelligently discover script based on topic"""
        if not self.scripts_path.exists():
            return None, None

        # Get all text files in scripts folder
        script_files = list(self.scripts_path.glob("*.txt"))
        if not script_files:
            return None, None

        # Try exact topic match first
        topic_slug = self._slugify(topic)
        for script_file in script_files:
            if topic_slug in self._slugify(script_file.stem):
                content = self._load_specific_file(str(script_file))
                if content:
                    return content, script_file.name

        # Try partial match
        for script_file in script_files:
            if any(word in self._slugify(script_file.stem)
                   for word in topic_slug.split('_')[:3]):
                content = self._load_specific_file(str(script_file))
                if content:
                    return content, script_file.name

        # Use first available script
        first_script = script_files[0]
        content = self._load_specific_file(str(first_script))
        return content, first_script.name if content else None

    def _slugify(self, text: str) -> str:
        """Convert text to slug for matching"""
        return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')

    def _generate_fallback_script(self, topic: str, duration: str, style: str) -> str:
        """
        Generate a proportional fallback script sized to the requested duration.
        Handles both range strings ('2-3 minutes') and direct strings ('5 min', '10 min').
        """
        import re as _re

        # Parse target minutes from any format
        _mins = 5  # default
        _m = _re.search(r'(\d+)', str(duration or "5"))
        if _m:
            _mins = int(_m.group(1))
            if _mins > 30:  # pure-seconds value (e.g. "300")
                _mins = max(1, _mins // 60)
            # Range strings like "2-3 minutes" → take the higher bound
            _m2 = _re.search(r'\d+\D+(\d+)', str(duration))
            if _m2:
                _mins = int(_m2.group(1))

        target_words = _mins * 150  # 150 wpm spoken delivery

        # Core sections — ~100 words each, style-neutral
        _sections = [
            (
                f"Have you ever wondered what most people get wrong about {topic}? "
                f"That question is worth sitting with, because the honest answer changes "
                f"how you approach everything that follows. Today we're going to give you "
                f"a clear, grounded breakdown of {topic} — what it actually is, why it matters, "
                f"and what the evidence says about the best way to engage with it."
            ),
            (
                f"Let's start with the foundations. {topic} is one of those subjects where "
                f"the popular understanding and the accurate understanding are often quite different. "
                f"The simplified version is easy to share and easy to remember — but it "
                f"regularly leads people to the wrong conclusions. "
                f"Building from accurate foundations makes every subsequent insight more useful."
            ),
            (
                f"Here's a common misconception about {topic}: that it works the same way "
                f"in every situation. In reality, context matters enormously. "
                f"Experts consistently find that outcomes vary significantly depending on "
                f"specific circumstances, individual factors, and timing. "
                f"Correcting this misconception isn't just academic — it directly improves "
                f"the decisions you make."
            ),
            (
                f"So what does the evidence actually show about {topic}? "
                f"Research points to a few consistent patterns. First, early engagement "
                f"consistently outperforms delayed response. Second, quality of information "
                f"matters more than quantity — having a few accurate insights beats having "
                f"a large collection of half-understood facts. "
                f"Third, applying what you learn matters more than simply knowing it."
            ),
            (
                f"Let's look at how this plays out practically. When people apply a "
                f"well-grounded understanding of {topic}, they tend to make fewer costly "
                f"mistakes, recover faster when things go wrong, and build more durable "
                f"results over time. "
                f"The difference between those who do well and those who struggle is rarely "
                f"about raw intelligence — it's almost always about the quality of their "
                f"foundational understanding."
            ),
            (
                f"One risk that deserves more attention: treating {topic} as a fixed, "
                f"static subject rather than one that continues to develop. "
                f"Staying current matters. The best sources are those that distinguish "
                f"between what is well-established, what is emerging, and what remains uncertain. "
                f"Intellectual honesty about the limits of current knowledge is itself a "
                f"mark of a credible source."
            ),
            (
                f"Here's the practical takeaway from everything we've covered. "
                f"If you do one thing after watching this, make it this: identify the single "
                f"most important thing you learned about {topic} today, and take one specific "
                f"action based on it within the next 48 hours. "
                f"Not a plan. Not a note to self. One concrete step. "
                f"That's the gap most people never close — and closing it is what separates "
                f"people who benefit from information from those who just collect it."
            ),
            (
                f"To summarise what we've covered: {topic} is more nuanced than the popular "
                f"version suggests, context and timing shape outcomes significantly, "
                f"early and accurate engagement consistently wins, and acting on good "
                f"information matters more than accumulating more of it. "
                f"If you found this useful, share it with someone who would benefit — "
                f"good information spreads best person to person. "
                f"Subscribe for more content that prioritises accuracy over simplicity, "
                f"and we'll see you in the next video."
            ),
        ]

        parts = []
        word_count = 0
        idx = 0
        while word_count < target_words:
            section = _sections[idx % len(_sections)]
            parts.append(section)
            word_count += len(section.split())
            idx += 1
            if idx >= len(_sections) * 3:
                break

        result = "\n\n".join(parts)
        words = result.split()
        if len(words) > int(target_words * 1.05):
            result = " ".join(words[:int(target_words * 1.05)])
        return result

    def list_available_scripts(self) -> List[Dict[str, str]]:
        """List all available scripts in /scripts folder"""
        if not self.scripts_path.exists():
            return []

        scripts = []
        for script_file in self.scripts_path.glob("*.txt"):
            scripts.append({
                "filename": script_file.name,
                "path": str(script_file),
                "size": script_file.stat().st_size,
                "modified": script_file.stat().st_mtime
            })

        return scripts