# thumbnail_pipeline_tester.py - PATCHED VERSION
# Tests the enhanced semantic intelligence patch

import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Any

# Import patched modules
from thumbnail_caption_generator import generate_thumbnail_text
from thumbnail_query_builder import ThumbnailQueryBuilder
from stock_image_fetcher import UnifiedStockImageFetcher
from image_pipeline import ImagePipeline
from thumbnail_composer import ThumbnailComposer
from thumbnail_scorer import ThumbnailScorer
from face_detector import FaceDetector

# Import semantic patch components for verification
try:
    from semantic_intelligence_patch import (
        SemanticScorer,
        compute_score_semantic,
        patch_build_queries_additions,
        patch_generate_candidates_domain_captions,
        get_domain_captions,
        _DOMAIN_SEMANTIC_PROFILES
    )

    PATCH_LOADED = True
    print("✅ Semantic intelligence patch loaded")
except ImportError as e:
    PATCH_LOADED = False
    print(f"⚠️ Semantic patch not loaded: {e}")
    print("   Run with original pipeline (limited semantic enhancement)")

# ============================================================
# ENHANCED TEST TOPICS — includes specific medical conditions
# ============================================================

TEST_CASES: List[Dict[str, Any]] = [
    # ── MEDICAL (should produce symptom-specific captions & images) ──
    {
        "topic": "Early Signs of Diabetes",
        "script": """
        Most people ignore the early warning signs of diabetes.
        Frequent urination, excessive thirst, and blurred vision often appear first.
        Fatigue and slow-healing wounds are also common indicators.
        By the time you notice these symptoms, blood sugar has been high for months.
        """,
        "hooks": ["The Sugar Warning Signs"],
        "agent_result": {
            "thumbnail_text": ["Diabetes MYTH vs TRUTH", "THEY LIED ABOUT Sugar", "STOP IGNORING Signs"],
            "domain_hint": {"domain": "health", "subdomain": "diabetes"}
        }
    },
    {
        "topic": "Stroke Symptoms You Should Never Ignore",
        "script": """
        A stroke can happen without dramatic collapse.
        Facial drooping, arm weakness, and sudden speech problems are critical signs.
        Every minute without treatment destroys brain cells.
        The FAST test could save your life or someone else's.
        """,
        "hooks": ["Time Is Brain"],
        "agent_result": {
            "thumbnail_text": ["STROKE Warning Signs", "FAST Test Saves Lives", "Don't Ignore These Symptoms"],
            "domain_hint": {"domain": "health", "subdomain": "stroke"}
        }
    },
    {
        "topic": "High Blood Pressure Silent Damage",
        "script": """
        Hypertension has no obvious symptoms until organs are already damaged.
        Your heart works harder, arteries stiffen, and kidneys slowly fail.
        Most patients discover high blood pressure during routine checkups.
        By then, some damage may already be permanent.
        """,
        "hooks": ["The Silent Killer Inside You"],
        "agent_result": {
            "thumbnail_text": ["SILENT KILLER Inside You", "BP Damage Is REAL", "Check Before It's Too Late"],
            "domain_hint": {"domain": "health", "subdomain": "hypertension"}
        }
    },
    {
        "topic": "Kidney Disease Warning Signs",
        "script": """
        Chronic kidney disease develops silently for years.
        Swollen ankles, foamy urine, and extreme fatigue appear only in later stages.
        Many people need dialysis before they even know their kidneys were failing.
        """,
        "hooks": ["Your Kidneys Are Suffering"],
        "agent_result": {
            "thumbnail_text": ["KIDNEY Disease Signs", "Your Kidneys Are Suffering", "Don't Ignore Fatigue"],
            "domain_hint": {"domain": "health", "subdomain": "kidney"}
        }
    },
    {
        "topic": "Heart Attack Early Warnings",
        "script": """
        Days before a heart attack, the body often sends subtle warnings.
        Chest discomfort, unusual fatigue, and shortness of breath may appear.
        Many victims dismiss these signs until it is too late.
        """,
        "hooks": ["Your Heart Is Begging You"],
        "agent_result": {
            "thumbnail_text": ["HEART ATTACK Warnings", "Your Heart Is Begging", "Days Before Disaster"],
            "domain_hint": {"domain": "health", "subdomain": "cardiology"}
        }
    },

    # ── RELIGION / SPIRITUALITY (should produce scripture-aware captions) ──
    {
        "topic": "What The Quran Says About Patience",
        "script": """
        The Quran emphasizes patience as a form of worship and strength.
        Sabr is mentioned over seventy times in holy scripture.
        Allah promises that patience brings relief and divine reward.
        Understanding this verse changed my entire perspective on hardship.
        """,
        "hooks": ["A Quranic Secret"],
        "agent_result": {
            "thumbnail_text": ["QURAN Patience Secret", "Sabr Changes Everything", "Divine Reward Awaits"],
            "domain_hint": {"domain": "spirituality", "subdomain": "islam"}
        }
    },
    {
        "topic": "Powerful Bible Verses For Anxiety",
        "script": """
        Scripture offers deep comfort during anxious moments.
        Philippians 4:6-7 reminds believers to pray instead of worry.
        Isaiah 41:10 commands us not to fear because God is present.
        These verses have helped millions overcome mental distress.
        """,
        "hooks": ["God's Promise For Your Fear"],
        "agent_result": {
            "thumbnail_text": ["BIBLE Verses For Anxiety", "God's Promise", "Fear Not Scripture"],
            "domain_hint": {"domain": "spirituality", "subdomain": "christianity"}
        }
    },
    {
        "topic": "The Hidden Meaning Of Surah Al-Fatiha",
        "script": """
        Every Muslim recites Al-Fatiha daily but few understand its depth.
        This opening chapter summarizes the entire Quran's message.
        Its seven verses describe divine mercy, guidance, and human dependency.
        Scholars have written entire books about this single surah.
        """,
        "hooks": ["You've Been Reciting This Wrong"],
        "agent_result": {
            "thumbnail_text": ["AL-FATIHA Hidden Meaning", "You've Been Reciting Wrong", "Quran's Opening Secret"],
            "domain_hint": {"domain": "spirituality", "subdomain": "islam"}
        }
    },

    # ── PSYCHOLOGY (should produce psychology-specific captions) ──
    {
        "topic": "Signs You Are Being Gaslighted",
        "script": """
        Gaslighting slowly destroys your trust in your own memory.
        Manipulators deny saying things you clearly remember.
        They blame you for being too sensitive or forgetful.
        Over time, victims doubt their own perception of reality.
        """,
        "hooks": ["They Are Rewriting Your Reality"],
        "agent_result": {
            "thumbnail_text": ["GASLIGHTING Signs", "They're Rewriting Reality", "Trust Your Memory"],
            "domain_hint": {"domain": "psychology", "subdomain": "abuse"}
        }
    },
    {
        "topic": "Narcissistic Manipulation Tactics",
        "script": """
        Narcissists use love bombing, devaluation, and discard cycles.
        They isolate you from friends and family slowly.
        Silent treatment becomes a punishment for perceived slights.
        Learning these patterns helps victims break free.
        """,
        "hooks": ["The Psychological Trap"],
        "agent_result": {
            "thumbnail_text": ["NARCISSIST Tactics", "Love Bombing Trap", "Break Free Now"],
            "domain_hint": {"domain": "psychology", "subdomain": "personality"}
        }
    },
    {
        "topic": "Dopamine Detox For Focus",
        "script": """
        Constant phone checking rewires your brain for distraction.
        Dopamine loops make deep work feel impossible.
        A temporary detox can reset your attention span.
        """,
        "hooks": ["Your Brain Is Addicted To Scrolling"],
        "agent_result": {
            "thumbnail_text": ["DOPAMINE Detox", "Brain Addiction Fix", "Reset Your Focus"],
            "domain_hint": {"domain": "motivation", "subdomain": "productivity"}
        }
    },

    # ── TECHNOLOGY (should produce tech-specific captions) ──
    {
        "topic": "AI Is Replacing These Jobs First",
        "script": """
        Automation targets repetitive office and data entry work first.
        Customer service, translation, and basic coding are at highest risk.
        Workers need to adapt before displacement becomes widespread.
        """,
        "hooks": ["Your Job Might Not Exist Soon"],
        "agent_result": {
            "thumbnail_text": ["AI REPLACING Jobs", "Your Job At Risk", "Prepare Now"],
            "domain_hint": {"domain": "technology", "subdomain": "ai"}
        }
    },

    # ── CONSPIRACY (should produce conspiracy-specific captions) ──
    {
        "topic": "Banned Archaeological Discoveries",
        "script": """
        Certain artifacts contradict mainstream historical timelines.
        Critics claim evidence has been suppressed or hidden.
        Ancient structures suggest lost advanced technology.
        """,
        "hooks": ["History Was Rewritten"],
        "agent_result": {
            "thumbnail_text": ["BANNED Discoveries", "History Was Rewritten", "Hidden Artifacts"],
            "domain_hint": {"domain": "conspiracy", "subdomain": "archaeology"}
        }
    },

    # ── HISTORY (should produce history-specific captions) ──
    {
        "topic": "The Real Reason The Roman Empire Fell",
        "script": """
        Historians debate whether internal decay or barbarian invasions destroyed Rome.
        Economic collapse, military overspending, and corruption all played roles.
        The truth is more complex than most textbooks admit.
        """,
        "hooks": ["An Empire's Hidden Collapse"],
        "agent_result": {
            "thumbnail_text": ["ROME's Real Fall", "Empire Hidden Collapse", "Truth About Rome"],
            "domain_hint": {"domain": "history", "subdomain": "ancient"}
        }
    },

    # ── PHILOSOPHY (should produce philosophy-specific captions) ──
    {
        "topic": "Stoic Wisdom For Modern Anxiety",
        "script": """
        Marcus Aurelius wrote about controlling only what is within your power.
        Epictetus taught that suffering comes from desire, not events.
        These ancient ideas reduce modern stress effectively.
        """,
        "hooks": ["The Ancient Secret To Calm"],
        "agent_result": {
            "thumbnail_text": ["STOIC Wisdom", "Ancient Calm Secret", "Marcus Aurelius Fix"],
            "domain_hint": {"domain": "philosophy", "subdomain": "stoicism"}
        }
    },

    # ── GENERAL / MOTIVATION (baseline comparison) ──
    {
        "topic": "Build Unshakable Discipline",
        "script": """
        Motivation fades but systems and habits remain.
        Small daily actions compound into massive results.
        Most people quit before consistency pays off.
        """,
        "hooks": ["Stop Relying On Motivation"],
        "agent_result": {
            "thumbnail_text": ["UNSHAKABLE Discipline", "Motivation Fails", "Systems Win"],
            "domain_hint": {"domain": "motivation", "subdomain": "habits"}
        }
    },
    {
        "topic": "Overcome Procrastination Forever",
        "script": """
        Procrastination is an emotional regulation problem, not laziness.
        Fear of imperfection keeps people stuck.
        Starting badly beats waiting to start perfectly.
        """,
        "hooks": ["The Delay Is Destroying Your Future"],
        "agent_result": {
            "thumbnail_text": ["PROCRASTINATION Fix", "Delay Destroying Future", "Start Badly Now"],
            "domain_hint": {"domain": "motivation", "subdomain": "productivity"}
        }
    }
]

# ============================================================
# INITIALIZE SYSTEM
# ============================================================

print("\n" + "=" * 80)
print("THUMBNAIL PIPELINE TESTER — PATCHED VERSION")
print("=" * 80)

query_builder = ThumbnailQueryBuilder()
fetcher = UnifiedStockImageFetcher()
face_detector = FaceDetector()
pipeline = ImagePipeline()
composer = ThumbnailComposer(output_dir="thumbnail_batch_outputs")
scorer = ThumbnailScorer()

# Instantiate semantic components if available
if PATCH_LOADED:
    semantic_scorer = SemanticScorer()
    print(f"✅ Semantic scorer ready | profiles: {list(_DOMAIN_SEMANTIC_PROFILES.keys())}")
else:
    semantic_scorer = None

print("✅ All systems initialized")

# ============================================================
# OUTPUTS
# ============================================================

results = []
output_dir = Path("thumbnail_batch_outputs")
output_dir.mkdir(exist_ok=True)


# ============================================================
# HELPER: Domain summary
# ============================================================

def print_semantic_summary(query_data: Dict) -> None:
    """Print semantic metadata from patched query builder"""
    domain = query_data.get("domain", "unknown")
    subdomain = query_data.get("subdomain", "none")
    sem_profile = query_data.get("semantic_profile", domain)
    sem_weight = query_data.get("semantic_weight", 0.35)
    face_weight = query_data.get("face_weight", 0.30)

    print(f"   📌 Semantic Profile: {sem_profile}")
    if subdomain and subdomain != "none":
        print(f"   📌 Subdomain: {subdomain}")
    print(f"   📊 Semantic Weight: {sem_weight:.2f} | Face Weight: {face_weight:.2f}")


# ============================================================
# RUN TESTS
# ============================================================

print("\n" + "=" * 80)
print("RUNNING TESTS")
print("=" * 80)

for idx, case in enumerate(TEST_CASES, start=1):
    print("\n" + "=" * 80)
    print(f"TEST {idx}/{len(TEST_CASES)}")
    print(f"TOPIC: {case['topic']}")
    print("=" * 80)

    try:
        topic = case["topic"]
        script = case["script"]
        hooks = case["hooks"]
        agent_result = case.get("agent_result", {})

        # ----------------------------------------------------
        # Step 1: Generate caption — LLM lines from agent scored first
        # ----------------------------------------------------
        print("\n📝 STEP 1: Caption Generation")

        # Get LLM-generated thumbnail text from agent if available
        _agent_thumbnail_text = agent_result.get("thumbnail_text", [])

        caption = generate_thumbnail_text(
            topic=topic,
            script=script,
            hooks=hooks,
            llm_candidates=_agent_thumbnail_text or None,  # ← PATCHED: passes agent candidates
        )
        print(f"   🎯 Caption: {caption}")
        if _agent_thumbnail_text:
            print(f"   🤖 Agent provided {len(_agent_thumbnail_text)} candidate(s)")

        # ----------------------------------------------------
        # Step 2: Build queries (patched builder)
        # ----------------------------------------------------
        print("\n🔍 STEP 2: Query Building (Patched)")

        # Merge domain_hint from agent if available
        domain_hint = agent_result.get("domain_hint", {})

        query_data = query_builder.build_queries(
            topic=topic,
            script=script,
            hooks=hooks,
            caption=caption,
            domain_hint=domain_hint,  # ← PATCHED: passes pre-detected domain
        )

        print(f"   🧠 Intent: {query_data.get('search_intent')}")
        print(f"   🏷️ Domain: {query_data.get('domain')}")

        # Print semantic metadata if available
        if PATCH_LOADED:
            print_semantic_summary(query_data)

        print(f"   📋 Primary queries: {len(query_data['primary_queries'])}")
        print(f"   📋 Secondary queries: {len(query_data['secondary_queries'])}")

        # ----------------------------------------------------
        # Step 3: Fetch images (unchanged)
        # ----------------------------------------------------
        print("\n🖼️ STEP 3: Fetching Images")

        # Combine both pools for better coverage
        all_queries = (
                query_data["primary_queries"][:6] +
                query_data["secondary_queries"][:4]
        )

        images = fetcher.fetch_images(
            queries=all_queries,
            max_per_query=3
        )
        print(f"   📦 Images downloaded: {len(images)}")

        if not images:
            print("   ⚠️ No images downloaded, skipping...")
            continue

        # ----------------------------------------------------
        # Step 4: Semantic scoring & selection (patched)
        # ----------------------------------------------------
        print("\n⭐ STEP 4: Semantic Selection (Patched)")

        # Pass builder_result to enable semantic scoring
        selected = pipeline.select(
            images=images,
            topic=topic,
            script=script,
            hooks=hooks,
            builder_result=query_data  # ← PATCHED: passes domain/subdomain
        )

        if not selected:
            print("   ❌ No image selected by pipeline")
            continue

        print(f"   ✅ Provider: {selected.get('provider')}")
        print(f"   ⭐ Score: {selected.get('score')}")

        # Show semantic score if available
        if selected.get("semantic_score"):
            print(f"   📖 Semantic score: {selected.get('semantic_score')}")

        # Get local path
        local_path = selected.get('local_path') or selected.get('url')
        if not local_path:
            print("   ❌ No local path available")
            continue

        # ----------------------------------------------------
        # Step 5: Face detection (unchanged)
        # ----------------------------------------------------
        print("\n😀 STEP 5: Face Detection")
        face_data = face_detector.analyze_image(local_path)
        print(f"   Faces detected: {face_data.get('face_count', 0)}")
        if face_data.get('face_count', 0) > 0:
            print(f"   Dominant position: {face_data.get('dominant_position')}")
            print(f"   Eye visible: {face_data.get('eye_visible')}")

        # ----------------------------------------------------
        # Step 6: Compose thumbnail (unchanged)
        # ----------------------------------------------------
        print("\n🎬 STEP 6: Thumbnail Composition")
        compose_result = composer.compose(
            image_data=selected,
            caption=caption,
            topic=topic,
            builder_result=query_data
        )

        thumb_path = compose_result["thumbnail_path"]
        print(f"   ✅ Thumbnail: {thumb_path}")
        print(f"   📐 Layout: {compose_result.get('layout_used')}")
        print(f"   🎨 Composition score: {compose_result.get('composition_score')}")

        # ----------------------------------------------------
        # Step 7: Final scoring
        # ----------------------------------------------------
        print("\n🔥 STEP 7: Final Scoring")
        final_score = scorer.score_thumbnail(
            image_score=selected.get("score", 5.0),
            hook_score=8.0,
            emotion_weights={
                "fear": 1.0,
                "curiosity": 1.0,
                "urgency": 1.0
            },
            face_data=face_data
        )
        print(f"   Final Score: {final_score:.2f}")

        # ----------------------------------------------------
        # Save Results
        # ----------------------------------------------------
        results.append({
            "topic": topic,
            "caption": caption,
            "domain": query_data.get("domain"),
            "semantic_profile": query_data.get("semantic_profile"),
            "subdomain": query_data.get("subdomain"),
            "intent": query_data.get("search_intent"),
            "images_downloaded": len(images),
            "selected_provider": selected.get("provider"),
            "selected_score": selected.get("score"),
            "semantic_score": selected.get("semantic_score"),
            "face_count": face_data.get("face_count"),
            "eye_visible": face_data.get("eye_visible"),
            "final_score": final_score,
            "thumbnail_path": thumb_path,
            "layout": compose_result.get("layout_used"),
            "agent_thumbnail_candidates": _agent_thumbnail_text
        })

        # Small delay between tests to avoid rate limits
        time.sleep(2)

    except Exception as e:
        print(f"   ❌ ERROR: {e}")
        import traceback

        traceback.print_exc()

# ============================================================
# SAVE REPORT
# ============================================================

report_path = output_dir / "thumbnail_batch_report.json"

with open(report_path, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

# ============================================================
# SUMMARY
# ============================================================

print("\n" + "=" * 80)
print("FINAL SUMMARY")
print("=" * 80)

successful = len(results)
if successful > 0:
    avg_score = sum(r["final_score"] for r in results) / successful
else:
    avg_score = 0

print(f"✅ Successful Tests: {successful}/{len(TEST_CASES)}")
print(f"⭐ Average Score: {avg_score:.2f}")
print(f"📄 Report Saved: {report_path}")
print(f"🖼️ Output Folder: {output_dir}")

# Domain breakdown
if successful > 0:
    print("\n📊 DOMAIN BREAKDOWN")
    domain_counts = {}
    for r in results:
        domain = r.get("semantic_profile", r.get("domain", "unknown"))
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
    for domain, count in sorted(domain_counts.items()):
        print(f"   {domain}: {count} tests")

print("\n🏆 TOP 10 THUMBNAILS (by final score)")

sorted_results = sorted(
    results,
    key=lambda x: x["final_score"],
    reverse=True
)

print("\n{:<5} {:<8} {:<35} {:<30}".format(
    "Rank", "Score", "Topic", "Caption"
))
print("-" * 85)

for idx, item in enumerate(sorted_results[:10], start=1):
    topic_short = item["topic"][:34]
    caption_short = item["caption"][:29]
    print(f"{idx:3}.  {item['final_score']:6.2f}  {topic_short:<35} {caption_short:<30}")

# Semantic vs non-semantic score comparison
if PATCH_LOADED and successful > 0:
    sem_results = [r for r in results if r.get("semantic_profile", "general") != "general"]
    gen_results = [r for r in results if r.get("semantic_profile", "general") == "general"]

    if sem_results:
        sem_avg = sum(r["final_score"] for r in sem_results) / len(sem_results)
        print(f"\n📊 Semantic-weighted domains avg score: {sem_avg:.2f} ({len(sem_results)} tests)")
    if gen_results:
        gen_avg = sum(r["final_score"] for r in gen_results) / len(gen_results)
        print(f"📊 General domain avg score: {gen_avg:.2f} ({len(gen_results)} tests)")

    # Show agent-enhanced vs non-enhanced comparison
    agent_enhanced = [r for r in results if r.get("agent_thumbnail_candidates")]
    if agent_enhanced:
        agent_avg = sum(r["final_score"] for r in agent_enhanced) / len(agent_enhanced)
        print(f"\n🤖 Agent thumbnail candidates provided: {len(agent_enhanced)} tests")
        print(f"   Agent-enhanced avg score: {agent_avg:.2f}")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)

# Optional: open a sample thumbnail
print("\n💡 To view thumbnails, open:")
print(f"   {output_dir.resolve()}")