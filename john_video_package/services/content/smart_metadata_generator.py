# john_video_package/services/content/smart_metadata_generator.py
"""
SmartMetadataGenerator
Thin wrapper that pulls metadata from Three6TeensScriptAgent.
All title / description / tag / thumbnail generation is done by the AI agent —
no hard-coded templates here.

Changes in this version
───────────────────────
• generate_unique_title() now prefers agent "titles" list (5 options) over
  the single "title" key, cycling through them to avoid duplicates across
  multiple videos generated in the same session.
• generate_thumbnail_text() returns a proper dict — the old version returned
  raw list items which broke EnhancedThumbnailGenerator's key expectations.
• _rule_based_description() no longer uses raw script as a preview (avoids
  leaking [VISUAL:…] cues into the YouTube description).
• set_cached_metadata() validates keys and warns about missing ones so
  silent fallbacks are always visible in logs.
• clear_cache() added so the pipeline can reset between videos without
  instantiating a new object.
"""

import logging
import re
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


# Keys the agent result must contain for full metadata to be served from cache
_REQUIRED_AGENT_KEYS = {"title", "description", "tags", "thumbnail_text"}


class SmartMetadataGenerator:
    """
    Used by EnhancedMultiPlatformDistributor and VideoPipeline to produce
    upload-ready metadata.

    Workflow
    ────────
    1. Pipeline calls agent.generate() → gets full result dict.
    2. Pipeline calls metadata.set_cached_metadata(agent_result).
    3. Distributor calls generate_unique_title() / generate_tags() / etc.
       → served instantly from cache, zero extra API calls.

    If no cache is set (or a key is missing), clean rule-based fallbacks fire
    so the distributor never crashes.
    """

    def __init__(self):
        self._cached: Optional[Dict] = None
        self._used_title_sigs: set = set()   # dedup across same-session videos
        logger.info("✅ SmartMetadataGenerator ready")

    # ──────────────────────────────────────────────────────────────────────────
    # CACHE API
    # ──────────────────────────────────────────────────────────────────────────

    def set_cached_metadata(self, agent_result: Dict) -> None:
        """
        Store the full result dict from Three6TeensScriptAgent.generate().

        Expected keys: title, titles, description, tags, thumbnail_text,
                       topic, tone_used
        Logs a warning for any missing key so silent fallbacks are visible.
        """
        missing = _REQUIRED_AGENT_KEYS - set(agent_result.keys())
        if missing:
            logger.warning(f"⚠️ Agent result missing keys: {missing} — fallbacks will fire")

        self._cached = agent_result
        logger.info(f"📦 Metadata cached | topic='{agent_result.get('topic', '?')}' "
                    f"| tone='{agent_result.get('tone_used', '?')}'")

    def clear_cache(self) -> None:
        """Reset cache between videos when reusing the same instance."""
        self._cached = None
        logger.info("🗑️ Metadata cache cleared")

    def enrich_with_seo(
            self,
            topic: str,
            script: str,
            scenes: Optional[List[Dict]] = None,
            video_duration: float = 0.0,
    ) -> Dict:
        """
        Run SEO enrichment on top of cached agent metadata.
        Returns the full SEO-enriched metadata object.
        Should be called AFTER set_cached_metadata().
        """
        try:
            from john_video_package.services.content.seo_metadata_enricher import SEOMetadataEnricher
        except ImportError:
            try:
                from seo_metadata_enricher import SEOMetadataEnricher
            except ImportError:
                logger.error("❌ seo_metadata_enricher not found")
                return {}

        enricher = SEOMetadataEnricher()
        agent_meta = self._cached or {}
        enriched = enricher.enrich(
            topic=topic,
            script=script,
            agent_meta=agent_meta,
            scenes=scenes,
            video_duration=video_duration,
        )
        self._enriched = enriched
        logger.info(
            "🎯 SEO enrichment complete | domain=%s | seo_score=%.1f",
            enriched.get("domain", "?"),
            enriched.get("seo_score", 0.0),
        )
        return enriched

    def get_enriched_metadata(self) -> Optional[Dict]:
        """Return the last SEO-enriched metadata object, or None."""
        return getattr(self, "_enriched", None)

    def get_full_upload_metadata(self, topic: str, script: str) -> Dict:
        """
        Return the upload-ready metadata dict.
        Prefers enriched SEO data where available; falls back to cached agent data.
        """
        enriched = self.get_enriched_metadata() or {}
        return {
            "title": enriched.get("primary_title") or (self._cached.get("title", topic) if self._cached else topic),
            "alternative_titles": enriched.get("alternative_titles", []),
            "description": enriched.get("seo_description") or (
                self._cached.get("description", "") if self._cached else ""),
            "tags": enriched.get("youtube_tags") or (self._cached.get("tags", []) if self._cached else []),
            "thumbnail_text": self._cached.get("thumbnail_text", []) if self._cached else [],
            "timestamps": enriched.get("timestamps", []),
            "hashtags": enriched.get("hashtags", []),
            "search_keywords": enriched.get("search_keywords", []),
            "semantic_entities": enriched.get("semantic_entities", []),
            "seo_score": enriched.get("seo_score", 0.0),
            "thumbnail_alignment_score": enriched.get("thumbnail_alignment_score", 0.0),
            "domain": enriched.get("domain", ""),
            "subdomain": enriched.get("subdomain", ""),
        }

    # ──────────────────────────────────────────────────────────────────────────
    # PUBLIC INTERFACE
    # ──────────────────────────────────────────────────────────────────────────

    def generate_unique_title(
        self,
        topic: str,
        video_duration: float,
        style: str = "auto",
    ) -> str:
        """
        Return the best available AI-generated title, deduplicating across
        videos generated in the same session.

        Preference order:
          1. agent "titles" list  (5 options — cycles to avoid duplicates)
          2. agent "title" single key
          3. rule-based fallback
        """
        if self._cached:
            # Prefer the full titles list so we can avoid duplicates
            titles = self._cached.get("titles") or []
            if not titles and self._cached.get("title"):
                titles = [self._cached["title"]]

            for title in titles:
                title = title.strip()
                if not title:
                    continue
                # Enforce YouTube 100-char limit (display limit ~60, hard limit 100)
                if len(title) > 100:
                    title = title[:97] + "..."
                sig = re.sub(r"[^\w]", "", title.lower())
                if sig not in self._used_title_sigs:
                    self._used_title_sigs.add(sig)
                    logger.info(f"🎯 Agent title: '{title}'")
                    return title

            # All agent titles already used — fall through to rule-based
            logger.warning("⚠️ All agent titles already used — falling back to rule-based")

        return self._rule_based_title(topic, video_duration)

    def generate_timestamp_description(
        self,
        script_content: str,
        video_duration: float,
        topic: str,
    ) -> str:
        """Return AI-generated description if cached, else rule-based."""
        if self._cached and self._cached.get("description"):
            desc = self._cached["description"].strip()
            logger.info("📄 Using agent description")
            return desc

        return self._rule_based_description(topic, script_content, video_duration)

    def generate_tags(self, topic: str) -> List[str]:
        """Return AI-generated tags if cached, else rule-based."""
        if self._cached and self._cached.get("tags"):
            tags = [t.strip() for t in self._cached["tags"] if t.strip()]
            logger.info(f"🏷️ Agent tags ({len(tags)}): {tags[:5]}")
            return tags[:15]   # YouTube allows up to 500 chars / ~15 tags

        return self._rule_based_tags(topic)

    def generate_thumbnail_text(self, topic: str, title: str) -> Dict[str, str]:
        """
        Return thumbnail text dict with keys:
            main_title, subtitle, attention_grabber

        Compatible with EnhancedThumbnailGenerator.
        """
        if self._cached and self._cached.get("thumbnail_text"):
            options = self._cached["thumbnail_text"]
            # thumbnail_text from agent is a list of 3 short strings
            main    = self._clean_thumb(options[0] if len(options) > 0 else "")
            sub     = self._clean_thumb(options[1] if len(options) > 1 else "")
            grabber = self._clean_thumb(options[2] if len(options) > 2 else "")

            # Fill any blanks so the thumbnail generator always gets real values
            topic_short = " ".join(topic.upper().split()[:3])
            main    = main    or topic_short
            sub = sub or "Simply Explained"
            grabber = grabber or "WATCH NOW"

            logger.info(f"🖼️ Agent thumbnail: '{main}' / '{sub}' / '{grabber}'")
            return {
                "main_title":        main,
                "subtitle":          sub,
                "attention_grabber": grabber,
            }

        # Fallback
        topic_short = " ".join(topic.upper().split()[:3])
        title_short = title[:25].upper() if title else topic_short
        return {
            "main_title":        topic_short,
            "subtitle":          "Complete guide",
            "attention_grabber": "MUST WATCH",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # RULE-BASED FALLBACKS
    # ──────────────────────────────────────────────────────────────────────────

    def _rule_based_title(self, topic: str, duration: float) -> str:
        clean = " ".join(topic.split()).title()
        candidates = [
            f"{clean}: What You Need to Know",
            f"Understanding {clean}",
            f"{clean} Explained Simply",
            f"What is {clean}?",
            f"{clean} — The Full Breakdown",
            f"{clean} - Complete Guide",
        ]
        for c in candidates:
            c = c[:100]
            sig = re.sub(r"[^\w]", "", c.lower())
            if sig not in self._used_title_sigs:
                self._used_title_sigs.add(sig)
                return c
        return f"{clean[:90]} Guide"

    def _rule_based_description(
        self,
        topic: str,
        script: str,
        duration: float,
    ) -> str:
        mins = int(duration // 60)
        secs = int(duration % 60)
        dur_str = f"{mins}m {secs}s" if mins else f"{secs}s"

        # Strip visual/section cues before using as preview
        clean_script = re.sub(r'\[(?:VISUAL|SECTION):[^\]]*\]', '', script)
        clean_script = re.sub(r'\n{2,}', ' ', clean_script).strip()
        preview = (clean_script[:220] + "…") if len(clean_script) > 220 else clean_script

        return (
            f"📚 {topic.title()} — Full Breakdown\n\n"
            f"{preview}\n\n"
            f"⏱️ VIDEO LENGTH: {dur_str}\n\n"
            f"🔔 Subscribe for more honest, evidence-based content!\n\n"
            f"⚠️ Educational purposes only. "
            f"Always consult a qualified professional for advice specific to your situation.\n\n"
            f"#{re.sub(r'[^a-zA-Z0-9]', '', topic.title())} #Educational #Guide"
        )

    @staticmethod
    def _rule_based_tags(topic: str) -> List[str]:
        words  = [w.lower() for w in topic.split() if len(w) > 3]
        extras = [
            "educational", "guide", "explained", "information",
            "tips", "learn", "facts", "overview", "awareness",
        ]
        seen, tags = set(), []
        for t in words + extras:
            if t not in seen and len(tags) < 15:
                seen.add(t)
                tags.append(t)
        return tags

    # ──────────────────────────────────────────────────────────────────────────
    # INTERNAL HELPERS
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _clean_thumb(text: str) -> str:
        """Strip quotes, leading/trailing whitespace, and truncate to 30 chars."""
        return text.strip().strip('"').strip("'")[:30]