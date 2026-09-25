"""
pipeline.py
────────────
The single entry point for the video generation pipeline.

This module owns the stage ordering and data flow. No other module knows
about any other module — they all communicate through this orchestrator.

Usage
─────
    pipeline = VideoPipeline(config)

    result = await pipeline.run(
        topic="placenta praevia",
        duration="5 min",
        audience="general",
        script_file=None,     # optional: path to a .txt script on disk
    )

    result["final_script"]     # str — full polished script
    result["hook"]             # str — locked hook
    result["hooks"]            # list[str] — all 5 hooks
    result["metadata"]         # dict — title, description, tags, thumbnail_text
    result["shorts"]           # list[str]
    result["score"]            # int — body quality score
    result["strategy_used"]    # dict — from StrategyUpdater
    result["agent_result"]     # dict — raw Three6TeensScriptAgent output
"""

import logging
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class VideoPipeline:
    """
    Seven-stage video generation pipeline.

    Stage 1 — Generation      : Three6TeensScriptAgent produces full package
    Stage 2 — Hook lock       : HookVault selects and freezes best hook
    Stage 3 — Body enhancement: ViralEngineV4 rewrites body only
    Stage 4 — Variants + best : VariantGenerator + BestScriptSelector
    Stage 5 — Pacing          : AdaptivePacingEngine adds breathing room
    Stage 6 — Metadata        : SmartMetadataGenerator serves cached data
    Stage 7 — Learning loop   : MetricsCollector → Analyzer → Updater → Store
    """

    def __init__(self, config=None):
        self.config = config or {}
        self._init_components()

    def _init_components(self):
        # Import here to keep each module independently testable
        from three6teens_script_agent import Three6TeensScriptAgent
        from script_loader          import ScriptLoader
        from hook_vault             import HookVault
        from viral_engine_v4        import ViralEngineV4
        from variant_generator      import VariantGenerator, ScriptScorer, BestScriptSelector
        from pacing                 import AdaptivePacingEngine
        from smart_metadata_generator import SmartMetadataGenerator
        from metrics_collector      import MetricsCollector
        from performance_analyzer   import PerformanceAnalyzer
        from strategy_updater       import StrategyUpdater
        from learning_store         import LearningStore

        self.agent     = Three6TeensScriptAgent(
            groq_api_key=self.config.get("groq_api_key"),
            openrouter_api_key=self.config.get("openrouter_api_key"),
        )
        self.loader    = ScriptLoader(self.config)
        self.engine    = ViralEngineV4()
        scorer         = ScriptScorer()
        self.variants  = VariantGenerator(self.engine)
        self.selector  = BestScriptSelector(scorer)
        self.pacer     = AdaptivePacingEngine()
        self.metadata  = SmartMetadataGenerator()
        self.metrics   = MetricsCollector()
        self.analyzer  = PerformanceAnalyzer()
        self.updater   = StrategyUpdater()
        self.store     = LearningStore()

        logger.info("✅ VideoPipeline initialised")

    # ── Main entry point ───────────────────────────────────────────────────────

    async def run(
        self,
        topic: str,
        duration: str = "5 min",
        audience: str = "general",
        tone: str = "auto",
        outline: str = "",
        custom_instructions: str = "",
        script_file: Optional[str] = None,
        video_performance_data: Optional[Dict] = None,
    ) -> Dict:
        """
        Run the full pipeline for one topic.

        Parameters
        ──────────
        topic                    : subject of the video
        duration                 : e.g. "5 min", "8 min", "2-3 minutes"
        audience                 : "general" | "students" | "beginners" | …
        tone                     : "auto" | "medical_serious" | …
        outline                  : optional content guide
        custom_instructions      : extra prompt instructions
        script_file              : path to a pre-written script (.txt) on disk
        video_performance_data   : dict with ctr, retention, views, etc.
                                   for learning loop; omit on first run
        """

        # ── Stage 7 setup: load strategy from learning loop ─────────────────
        strategy = self._load_strategy(topic, video_performance_data)

        # ── Stage 1: Generate full content package ───────────────────────────
        logger.info(f"▶ Stage 1 — generation | topic='{topic}' | duration={duration}")

        # If a script file is provided, load it but still use agent for hooks/metadata
        preloaded_script = None
        if script_file:
            loaded = await self.loader.load_script(
                topic, duration=duration, script_file=script_file
            )
            if loaded.get("content"):
                preloaded_script = loaded["content"]
                logger.info(f"📄 Pre-loaded script from: {loaded['source']}")

        agent_result = await self.agent.generate(
            topic=topic,
            duration=duration,
            tone=tone,
            audience=audience,
            outline=outline,
            custom_instructions=custom_instructions,
        )

        # If pre-loaded script exists, substitute it in but keep agent hooks/metadata
        if preloaded_script:
            agent_result["script"] = preloaded_script
            agent_result["clean_script"] = self.agent._strip_visual_cues(preloaded_script)
            logger.info("📄 Using disk script + agent hooks/metadata")

        # ── Stage 2: Lock hook ───────────────────────────────────────────────
        logger.info("▶ Stage 2 — locking hook")
        from hook_vault import HookVault
        vault = HookVault()
        vault.lock(
            hooks=agent_result["hooks"],
            topic=topic,
            tone=agent_result["tone_used"],
        )

        # ── Stage 3: Body enhancement ────────────────────────────────────────
        logger.info("▶ Stage 3 — body enhancement")
        raw_script = agent_result["clean_script"]
        body = vault.strip_hook(raw_script)
        enhanced_body = self.engine.rewrite(body, topic, strategy=strategy)

        # ── Stage 4: Variants + best selection ──────────────────────────────
        logger.info("▶ Stage 4 — variants + scoring")
        variants = self.variants.generate(enhanced_body, topic, strategy=strategy)
        best_name, best_body, best_score = self.selector.select(variants)

        # Reattach hook and run safety guard
        best_script = vault.reattach(best_body)
        best_script = vault.guard(best_script)

        # ── Stage 5: Pacing ──────────────────────────────────────────────────
        logger.info("▶ Stage 5 — pacing")
        final_script = self.pacer.apply(best_script)

        # ── Stage 6: Metadata ────────────────────────────────────────────────
        logger.info("▶ Stage 6 — metadata")
        self.metadata.set_cached_metadata(agent_result)
        word_count = len(final_script.split())
        video_duration_secs = word_count / 2.5  # ~150 wpm / 60

        title = self.metadata.generate_unique_title(topic, video_duration_secs)
        description = self.metadata.generate_timestamp_description(
            final_script, video_duration_secs, topic
        )
        tags = self.metadata.generate_tags(topic)
        thumbnail = self.metadata.generate_thumbnail_text(topic, title)

        metadata = {
            "title":          title,
            "titles":         agent_result.get("titles", [title]),
            "description":    description,
            "tags":           tags,
            "thumbnail_text": thumbnail,
        }

        # ── Stage 7: Learning loop ────────────────────────────────────────────
        if video_performance_data:
            self._run_learning_loop(
                topic=topic,
                script=final_script,
                score=best_score,
                variant_used=best_name,
                performance_data=video_performance_data,
            )

        logger.info(f"✅ Pipeline complete | words={word_count} | score={best_score} | hook locked ✓")

        return {
            "final_script":   final_script,
            "hook":           vault.get_primary(),
            "hooks":          vault.get_all(),
            "shorts":         agent_result.get("shorts", []),
            "metadata":       metadata,
            "score":          best_score,
            "variant_used":   best_name,
            "strategy_used":  strategy,
            "agent_result":   agent_result,
            "topic":          topic,
            "duration":       duration,
            "tone":           agent_result["tone_used"],
        }

    # ── Learning loop ──────────────────────────────────────────────────────────

    def _load_strategy(
        self,
        topic: str,
        performance_data: Optional[Dict],
    ) -> Dict:
        """Load strategy from learning store or derive from current performance data."""
        if not performance_data:
            return {}

        metrics  = self.metrics.collect(performance_data)
        insights = self.analyzer.analyze(metrics)
        strategy = self.updater.update(insights)

        logger.info(f"📊 Strategy loaded: {strategy}")
        return strategy

    def _run_learning_loop(
        self,
        topic: str,
        script: str,
        score: int,
        variant_used: str,
        performance_data: Dict,
    ):
        """Store performance → insights → strategy for future runs."""
        metrics  = self.metrics.collect(performance_data)
        insights = self.analyzer.analyze(metrics)
        strategy = self.updater.update(insights)

        entry = {
            "topic":        topic,
            "score":        score,
            "variant_used": variant_used,
            "metrics":      metrics,
            "insights":     insights,
            "strategy":     strategy,
            "word_count":   len(script.split()),
        }
        self.store.add(entry)
        logger.info(f"📚 Learning store updated | insights={insights}")
