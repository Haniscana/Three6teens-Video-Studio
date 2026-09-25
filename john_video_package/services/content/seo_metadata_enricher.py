# john_video_package/services/content/seo_metadata_enricher.py

import re
import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_DOMAIN_INTENT: Dict[str, Dict[str, List[str]]] = {
    "medical": {
        "symptoms":    ["symptoms", "signs", "warning signs", "early signs", "indicators"],
        "conditions":  ["disease", "syndrome", "disorder", "condition", "illness"],
        "pain_points": ["pain", "fatigue", "weakness", "blurred vision", "frequent urination",
                        "weight loss", "nausea", "dizziness", "shortness of breath"],
        "search_verbs":["what causes", "how to treat", "how to prevent", "signs of",
                        "symptoms of", "is it dangerous", "when to see a doctor"],
        "authority":   ["doctors explain", "medical truth", "clinical evidence", "what studies show"],
    },
    "finance": {
        "pain_points": ["debt", "broke", "money problems", "financial stress", "can't save",
                        "living paycheck", "bad credit", "overspending"],
        "desire":      ["passive income", "financial freedom", "wealth building", "invest",
                        "retire early", "make money", "side hustle"],
        "search_verbs":["how to save", "how to invest", "best way to", "how to get out of debt",
                        "money mistakes", "why am I broke"],
        "authority":   ["financial experts say", "money truth", "proven strategy", "real numbers"],
    },
    "christian": {
        "concepts":    ["faith", "salvation", "grace", "prayer", "scripture", "bible verse",
                        "holy spirit", "jesus", "god", "gospel", "repentance"],
        "pain_points": ["doubt", "spiritual warfare", "sin", "temptation", "lost faith",
                        "unanswered prayer", "suffering"],
        "search_verbs":["what does the bible say", "signs from god", "how to pray",
                        "christian meaning", "bible truth about"],
    },
    "islamic": {
        "concepts":    ["quran", "hadith", "allah", "prophet", "salah", "zakat", "ramadan",
                        "halal", "haram", "dua", "tawakkul"],
        "pain_points": ["losing faith", "haram", "sins", "guidance", "struggling muslim"],
        "search_verbs":["what does islam say", "quran verse about", "islamic teaching",
                        "is it haram", "dua for"],
    },
    "buddhism": {
        "concepts":    ["dharma", "karma", "nirvana", "meditation", "mindfulness", "enlightenment",
                        "suffering", "impermanence", "buddha"],
        "pain_points": ["suffering", "attachment", "anxiety", "mind control", "anger"],
        "search_verbs":["buddhist teaching", "how to meditate", "what buddha said",
                        "path to peace", "let go of"],
    },
    "spirituality": {
        "concepts":    ["signs from universe", "spiritual awakening", "manifestation", "energy",
                        "soul", "consciousness", "divine", "higher self", "intuition"],
        "pain_points": ["lost", "disconnected", "no purpose", "spiritual void"],
        "search_verbs":["spiritual meaning", "signs you are", "what does it mean spiritually",
                        "how to connect"],
    },
    "relationships": {
        "pain_points": ["toxic relationship", "cheating", "breakup", "loneliness", "trust issues",
                        "communication problems", "divorce", "rejection", "attachment"],
        "desire":      ["healthy relationship", "find love", "fix relationship", "better communication"],
        "search_verbs":["signs of", "how to know if", "how to fix", "why does my partner",
                        "red flags in"],
    },
    "agriculture": {
        "concepts":    ["farming", "crop", "soil", "harvest", "livestock", "dairy", "irrigation",
                        "fertilizer", "pest control", "yield"],
        "pain_points": ["crop failure", "low yield", "soil degradation", "drought", "pests"],
        "desire":      ["profitable farming", "increase yield", "soil fertility", "organic farming",
                        "farm income"],
        "search_verbs":["how to grow", "best farming", "how to increase", "farm profit tips"],
    },
    "tech": {
        "concepts":    ["AI", "machine learning", "coding", "software", "automation", "data",
                        "algorithm", "cloud", "cybersecurity", "blockchain"],
        "pain_points": ["not tech savvy", "confused by AI", "tech overwhelm"],
        "search_verbs":["how to use", "what is", "best tool for", "beginner guide to",
                        "how AI works"],
    },
    "motivation": {
        "concepts":    ["success", "discipline", "mindset", "habits", "goals", "growth", "failure",
                        "resilience", "consistency"],
        "pain_points": ["procrastination", "lack of motivation", "self-doubt", "stuck in life",
                        "fear of failure"],
        "search_verbs":["how to stop", "how to be more", "secrets of successful", "why you fail",
                        "how to build"],
    },
    "conspiracy": {
        "concepts":    ["hidden truth", "they don't want you to know", "cover-up", "deep state",
                        "secret agenda", "suppressed information"],
        "search_verbs":["what they hide", "truth about", "real reason why", "what really happened"],
    },
    "history": {
        "concepts":    ["ancient", "empire", "civilization", "war", "revolution", "dynasty",
                        "historical truth", "forgotten history"],
        "search_verbs":["history of", "what really happened", "truth about history",
                        "forgotten story of"],
    },
    "education": {
        "concepts":    ["learning", "study tips", "student", "exam", "knowledge", "explained simply"],
        "search_verbs":["how to learn", "explained for beginners", "study guide", "understand"],
    },
    "general_viral": {
        "hooks":       ["most people don't know", "nobody talks about", "the truth about",
                        "shocking reality", "what they won't tell you"],
        "search_verbs":["how to", "why does", "what is", "is it true that", "best way to"],
    },
}

_EMOTIONAL_TRIGGERS = [
    "most people ignore", "nobody tells you", "shocking truth", "they won't tell you",
    "what doctors don't say", "hidden danger", "silent killer", "wake-up call",
    "changed my life", "eye-opening", "you need to know", "stop ignoring",
    "before it's too late", "proven method", "real reason why", "most common mistake",
]

_RETENTION_PHRASES = [
    "here's the thing", "what most people miss", "but here's what's surprising",
    "and that's not all", "stay with me", "this is important", "let me explain",
    "the real answer is", "what science shows", "the bottom line",
    "number one reason", "the key insight", "you won't believe",
    "before we go further", "here's the proof",
]


class SEOMetadataEnricher:

    def enrich(
        self,
        topic: str,
        script: str,
        agent_meta: Dict,
        scenes: Optional[List[Dict]] = None,
        video_duration: float = 0.0,
    ) -> Dict:
        try:
            domain, subdomain = self._detect_domain(topic, script)
            entities = self._extract_entities(script, domain)
            keywords = self._extract_search_keywords(topic, script, domain, entities)
            timestamps = self._build_timestamps(scenes, script, video_duration, domain)
            hashtags = self._build_hashtags(topic, domain, entities)
            tags = self._build_tags(topic, domain, entities, agent_meta.get("tags", []))
            alt_titles = self._score_titles(
                agent_meta.get("titles") or [agent_meta.get("title", topic)],
                topic, domain, keywords
            )
            primary_title = alt_titles[0]["title"] if alt_titles else agent_meta.get("title", topic)
            seo_desc = self._build_seo_description(
                topic, script, agent_meta.get("description", ""),
                timestamps, hashtags, domain
            )
            thumb_score = self._thumbnail_alignment_score(
                primary_title, agent_meta.get("thumbnail_text", [])
            )
            seo_score = self._compute_seo_score(
                primary_title, seo_desc, tags, keywords, hashtags, thumb_score, domain
            )

            return {
                "primary_title": primary_title,
                "alternative_titles": [t["title"] for t in alt_titles[1:]],
                "title_scores": alt_titles,
                "seo_description": seo_desc,
                "timestamps": timestamps,
                "hashtags": hashtags,
                "youtube_tags": tags,
                "search_keywords": keywords,
                "thumbnail_alignment_score": round(thumb_score, 2),
                "seo_score": round(seo_score, 2),
                "domain": domain,
                "subdomain": subdomain,
                "semantic_entities": entities,
            }
        except Exception as exc:
            logger.warning("SEOMetadataEnricher.enrich() failed: %s", exc)
            return self._bare_fallback(topic, agent_meta)

    def _detect_domain(self, topic: str, script: str) -> Tuple[str, str]:
        combined = (topic + " " + script[:1500]).lower()
        scores: Dict[str, float] = {}

        _med_kws = [
            "disease", "syndrome", "symptom", "diagnosis", "treatment",
            "virus", "bacteria", "cancer", "diabetes", "hypertension",
            "pregnancy", "blood", "surgery", "medication", "doctor",
            "hospital", "health", "medical", "organ", "immune",
        ]
        scores["medical"] = sum(2.0 for kw in _med_kws if kw in combined)

        _domain_kws = {
            "finance":       ["money", "invest", "wealth", "finance", "budget", "income", "stock"],
            "christian":     ["jesus", "christ", "bible", "gospel", "salvation", "church", "faith"],
            "islamic":       ["quran", "allah", "prophet", "muslim", "halal", "haram", "salah"],
            "buddhism":      ["buddha", "dharma", "karma", "nirvana", "meditation", "buddhist"],
            "spirituality":  ["spiritual", "manifes", "awakening", "universe", "soul", "energy"],
            "relationships": ["relationship", "partner", "marriage", "breakup", "love", "toxic"],
            "agriculture":   ["farm", "crop", "soil", "harvest", "livestock", "maize", "dairy"],
            "tech":          ["code", "software", "ai ", "machine learning", "algorithm", "data"],
            "motivation":    ["success", "mindset", "discipline", "habit", "goal", "failure"],
            "conspiracy":    ["hidden", "cover-up", "deep state", "secret", "they don't"],
            "history":       ["ancient", "empire", "war", "dynasty", "civilization", "historical"],
            "education":     ["learn", "study", "student", "explain", "understand", "knowledge"],
        }

        for dom, kws in _domain_kws.items():
            scores[dom] = sum(1.0 for kw in kws if kw in combined)

        scores["general_viral"] = 1.0
        best = max(scores, key=lambda d: scores[d])
        if scores[best] < 1.5:
            best = "general_viral"

        subdomain = ""
        intent_bank = _DOMAIN_INTENT.get(best, {})
        if intent_bank:
            sub_scores = {k: sum(1 for kw in v if kw in combined) for k, v in intent_bank.items()}
            subdomain = max(sub_scores, key=lambda k: sub_scores[k]) if sub_scores else ""

        return best, subdomain

    def _extract_entities(self, script: str, domain: str) -> List[str]:
        text = script.lower()
        found: List[str] = []

        intent_bank = _DOMAIN_INTENT.get(domain, {})
        for category, phrases in intent_bank.items():
            for phrase in phrases:
                if phrase in text:
                    found.append(phrase)

        for phrase in _EMOTIONAL_TRIGGERS:
            if phrase in text:
                found.append(phrase)

        for phrase in _RETENTION_PHRASES:
            if phrase in text:
                found.append(phrase)

        seen: set = set()
        unique: List[str] = []
        for e in found:
            if e not in seen:
                seen.add(e)
                unique.append(e)

        return unique[:20]

    def _extract_search_keywords(self, topic: str, script: str, domain: str, entities: List[str]) -> List[str]:
        kws: List[str] = []
        text = (topic + " " + script[:2000]).lower()

        intent_bank = _DOMAIN_INTENT.get(domain, {})
        topic_nouns = [w for w in re.sub(r"[^a-z0-9 ]", " ", topic.lower()).split()
                       if len(w) > 3 and w not in {"with", "about", "that", "this", "what", "from"}]

        for verb_phrase in intent_bank.get("search_verbs", []):
            for noun in topic_nouns[:3]:
                candidate = f"{verb_phrase} {noun}"
                if len(candidate) <= 60:
                    kws.append(candidate)

        for phrase in intent_bank.get("pain_points", []):
            if phrase in text:
                kws.append(phrase)

        kws.extend([e for e in entities if len(e) > 5])
        kws.extend([
            topic.lower(),
            f"{topic.lower()} explained",
            f"{topic.lower()} causes",
            f"what is {topic.lower()}",
        ])

        seen: set = set()
        unique: List[str] = []
        for k in kws:
            k_clean = k.strip()
            if k_clean and k_clean not in seen and len(k_clean) > 3:
                seen.add(k_clean)
                unique.append(k_clean)
        return unique[:25]

    def _build_timestamps(self, scenes: Optional[List[Dict]], script: str, video_duration: float, domain: str) -> List[Dict]:
        ts = (self._timestamps_from_scenes(scenes, domain) if scenes
              else self._timestamps_from_paragraphs(script, video_duration, domain))
        # YouTube chapters need 3+ entries, first at 0:00, each at least 10s apart
        ok = []
        for t in ts:
            if not ok or t["seconds"] - ok[-1]["seconds"] >= 10:
                ok.append(t)
        return ok if len(ok) >= 3 else []

    def _timestamps_from_scenes(self, scenes: List[Dict], domain: str) -> List[Dict]:
        timestamps = []
        current_time = 0.0

        for i, scene in enumerate(scenes):
            text = scene.get("text", "")
            duration = scene.get("duration", 5.0)
            label = self._semantic_chapter_label(text, i, domain)
            if label:
                mm = int(current_time // 60)
                ss = int(current_time % 60)
                timestamps.append({
                    "time": f"{mm:02d}:{ss:02d}",
                    "seconds": int(current_time),
                    "label": label,
                })
            current_time += duration

        out = []
        for ts in timestamps:
            if not out or out[-1]["label"] != ts["label"]:
                out.append(ts)
        return out

    def _timestamps_from_paragraphs(self, script: str, video_duration: float, domain: str) -> List[Dict]:
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", script) if p.strip()]
        if not paragraphs:
            return [{"time": "00:00", "seconds": 0, "label": "Introduction"}]

        if video_duration <= 0:
            total_words = len(script.split())
            video_duration = total_words / 150 * 60

        total_words = max(sum(len(p.split()) for p in paragraphs), 1)
        timestamps = []
        current_time = 0.0

        for i, para in enumerate(paragraphs):
            label = self._semantic_chapter_label(para, i, domain)
            if label and (not timestamps or timestamps[-1]["label"] != label):
                mm = int(current_time // 60)
                ss = int(current_time % 60)
                timestamps.append({
                    "time": f"{mm:02d}:{ss:02d}",
                    "seconds": int(current_time),
                    "label": label,
                })
            para_words = len(para.split())
            current_time += (para_words / total_words) * video_duration

        return timestamps[:12]

    def _semantic_chapter_label(self, text: str, index: int, domain: str) -> str:
        tl = text.lower()

        if index == 0:
            return "Introduction"
        if any(w in tl for w in ["subscribe", "comment", "follow", "thank you for watching", "that's all"]):
            return "Key Takeaway & Action Steps"
        if any(w in tl for w in ["myth", "misconception", "wrong", "false", "actually"]):
            return "The Common Myth Exposed"
        if any(w in tl for w in ["conclusion", "summary", "to sum up", "in summary", "wrap up"]):
            return "Summary"

        if domain == "medical":
            if any(w in tl for w in ["symptom", "sign", "warning", "notice"]):
                return "Warning Signs to Watch"
            if any(w in tl for w in ["cause", "why", "reason", "develop"]):
                return "What Causes This"
            if any(w in tl for w in ["treatment", "cure", "manage", "medication", "therapy"]):
                return "Treatment & Management"
            if any(w in tl for w in ["diagnos", "test", "doctor", "scan", "blood test"]):
                return "How It's Diagnosed"
            if any(w in tl for w in ["prevent", "avoid", "protect", "risk reduction"]):
                return "Prevention & Risk Reduction"
        elif domain == "finance":
            if any(w in tl for w in ["mistake", "error", "wrong", "avoid"]):
                return "Money Mistakes to Avoid"
            if any(w in tl for w in ["invest", "stock", "market", "portfolio"]):
                return "Investment Strategy"
            if any(w in tl for w in ["budget", "save", "expense", "spending"]):
                return "Budgeting & Saving"
        elif domain in ("christian", "islamic", "buddhism", "spirituality"):
            if any(w in tl for w in ["story", "parable", "example", "narrative"]):
                return "The Teaching Story"
            if any(w in tl for w in ["truth", "revealed", "real meaning"]):
                return "The Deeper Truth"
            if any(w in tl for w in ["prayer", "dua", "meditat", "practice"]):
                return "The Practice"
        elif domain == "relationships":
            if any(w in tl for w in ["red flag", "toxic", "warning", "sign"]):
                return "Warning Signs"
            if any(w in tl for w in ["heal", "fix", "improve", "better"]):
                return "How to Heal & Improve"
        elif domain == "agriculture":
            if any(w in tl for w in ["soil", "fertiliz", "compost", "nutrient"]):
                return "Soil & Nutrient Management"
            if any(w in tl for w in ["harvest", "yield", "profit", "income"]):
                return "Maximising Yield & Profit"
            if any(w in tl for w in ["pest", "disease", "fungal", "spray"]):
                return "Pest & Disease Control"

        _generic = [
            "Key Information", "Important Details", "What You Need to Know",
            "The Critical Facts", "Breaking It Down", "The Real Story",
            "Deep Dive", "Expert Insights",
        ]
        _w = re.sub(r"[^\w\s'-]", "", text).split()[:6]
        return " ".join(_w).title() if len(_w) >= 3 else _generic[min(index - 1, len(_generic) - 1)]

    def _build_hashtags(self, topic: str, domain: str, entities: List[str]) -> List[str]:
        raw: List[str] = []

        topic_clean = re.sub(r"[^a-zA-Z0-9 ]", "", topic).title()
        topic_slug = re.sub(r"\s+", "", topic_clean)
        raw.append(f"#{topic_slug}")

        _domain_hashtags = {
            "medical":       ["Health", "Medical", "HealthTips", "MedicalFacts", "Wellness"],
            "finance":       ["Money", "Finance", "FinanceTips", "WealthBuilding", "Investment"],
            "christian":     ["Faith", "Christian", "Bible", "Gospel", "Jesus"],
            "islamic":       ["Islam", "Muslim", "Quran", "Islamic", "Deen"],
            "buddhism":      ["Buddhism", "Mindfulness", "Meditation", "Buddha", "Dharma"],
            "spirituality":  ["Spiritual", "Spirituality", "Awakening", "Manifestation", "Soul"],
            "relationships": ["Relationships", "Love", "Dating", "RelationshipAdvice", "Healing"],
            "agriculture":   ["Farming", "Agriculture", "Farm", "FarmLife", "AgriTips"],
            "tech":          ["Technology", "AI", "Tech", "TechTips", "Innovation"],
            "motivation":    ["Motivation", "Success", "Mindset", "Growth", "Discipline"],
            "conspiracy":    ["Truth", "HiddenTruth", "WakeUp", "RealTalk", "Conspiracy"],
            "history":       ["History", "AncientHistory", "HistoryFacts", "Historical"],
            "education":     ["Education", "Learning", "Knowledge", "Study", "Explained"],
            "general_viral": ["Viral", "Facts", "DidYouKnow", "MindBlowing", "Educational"],
        }
        for ht in _domain_hashtags.get(domain, ["Educational", "Facts"]):
            raw.append(f"#{ht}")

        for entity in entities[:3]:
            slug = re.sub(r"[^a-zA-Z0-9]", "", entity.title())
            if len(slug) > 3:
                raw.append(f"#{slug}")

        seen: set = set()
        out: List[str] = []
        for ht in raw:
            lk = ht.lower()
            if lk not in seen:
                seen.add(lk)
                out.append(ht)
        return out[:15]

    def _build_tags(self, topic: str, domain: str, entities: List[str], agent_tags: List[str]) -> List[str]:
        tags: List[str] = []
        topic_words = [w.lower() for w in re.sub(r"[^a-z0-9 ]", " ", topic.lower()).split()
                       if len(w) > 2]

        tags.append(topic.lower())
        tags.extend(topic_words)

        intent_bank = _DOMAIN_INTENT.get(domain, {})
        for sv in intent_bank.get("search_verbs", [])[:3]:
            tags.append(f"{sv} {topic.lower()}"[:60])

        tags.extend([e for e in entities[:8] if len(e) > 3])

        for t in agent_tags:
            if t and len(t) > 2 and t not in tags:
                tags.append(t.lower())

        _evergreen = {
            "medical":       ["health tips", "medical facts", "symptoms explained", "health education"],
            "finance":       ["money tips", "personal finance", "financial advice", "how to save money"],
            "christian":     ["christian faith", "bible truth", "faith journey", "christian living"],
            "islamic":       ["islamic knowledge", "muslim lifestyle", "quran lessons"],
            "buddhism":      ["buddhist wisdom", "mindfulness practice", "meditation guide"],
            "spirituality":  ["spiritual growth", "spiritual truth", "spiritual journey"],
            "relationships": ["relationship tips", "love advice", "how to improve relationships"],
            "agriculture":   ["farming tips", "agricultural advice", "how to farm", "crop guide"],
            "tech":          ["technology explained", "ai tutorial", "tech for beginners"],
            "motivation":    ["motivational content", "success tips", "mindset shift"],
            "history":       ["history explained", "historical facts", "ancient history"],
            "education":     ["educational content", "learn something new", "explained simply"],
            "general_viral": ["interesting facts", "viral video", "did you know", "mind blowing facts"],
        }
        tags.extend(_evergreen.get(domain, ["educational", "guide", "explained"]))

        seen: set = set()
        unique: List[str] = []
        for t in tags:
            t_clean = t.strip().lower()
            if t_clean and t_clean not in seen and len(t_clean) > 2:
                seen.add(t_clean)
                unique.append(t_clean)
        return unique[:30]

    def _score_titles(self, titles: List[str], topic: str, domain: str, keywords: List[str]) -> List[Dict]:
        scored = []
        kw_set = set(k.lower() for k in keywords)

        for title in titles:
            if not title:
                continue
            tl = title.lower()

            ctr = 0.0
            if re.search(r"\d+", title):
                ctr += 0.3
            if any(w in tl for w in ["why", "how", "what", "when", "never"]):
                ctr += 0.2
            if any(w in tl for w in ["signs", "truth", "secret", "mistake", "warning"]):
                ctr += 0.3
            if title[0].isupper():
                ctr += 0.1
            if len(title) <= 60:
                ctr += 0.1
            ctr = min(ctr, 1.0)

            clarity = 1.0
            if title == title.upper():
                clarity -= 0.4
            if title.count("!") > 1:
                clarity -= 0.2
            if len(title) > 80:
                clarity -= 0.3
            clarity = max(clarity, 0.0)

            topic_words = set(re.sub(r"[^a-z0-9 ]", " ", topic.lower()).split())
            topic_overlap = sum(1 for w in topic_words if w in tl) / max(len(topic_words), 1)
            kw_overlap = sum(1 for k in list(kw_set)[:10] if k in tl) / 10
            search_rel = min((topic_overlap * 0.6 + kw_overlap * 0.4), 1.0)

            emo = 0.0
            if any(p in tl for p in _EMOTIONAL_TRIGGERS):
                emo += 0.5
            if any(w in tl for w in ["ignore", "dangerous", "silent", "hidden", "shocking"]):
                emo += 0.3
            if re.search(r"\?$", title.strip()):
                emo += 0.2
            emo = min(emo, 1.0)

            read = 0.0
            words = title.split()
            if 4 <= len(words) <= 12:
                read += 0.5
            if all(w[0].isupper() or not w[0].isalpha() for w in words if w):
                read += 0.3
            if not re.search(r"[A-Z]{4,}", title):
                read += 0.2
            read = min(read, 1.0)

            first_half = tl[:len(tl)//2]
            kw_front = sum(1 for k in list(kw_set)[:5] if k in first_half) / 5
            kw_place = min(kw_front, 1.0)

            total = ctr + clarity + search_rel + emo + read + kw_place
            score_pct = round((total / 6.0) * 100, 1)

            scored.append({
                "title": title,
                "score": score_pct,
                "breakdown": {
                    "ctr": round(ctr * 100),
                    "clarity": round(clarity * 100),
                    "search_relevance": round(search_rel * 100),
                    "emotional_pull": round(emo * 100),
                    "readability": round(read * 100),
                    "keyword_placement": round(kw_place * 100),
                }
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored or [{"title": topic, "score": 50.0, "breakdown": {}}]

    def _build_seo_description(
        self,
        topic: str,
        script: str,
        agent_description: str,
        timestamps: List[Dict],
        hashtags: List[str],
        domain: str,
    ) -> str:
        sections: List[str] = []

        if agent_description and len(agent_description) > 200:
            first_para = agent_description.split("\n")[0].strip()
            if first_para:
                sections.append(first_para)
        else:
            sentences = re.split(r"(?<=[.!?])\s+", script.strip())[:3]
            hook = " ".join(s.strip() for s in sentences if s.strip())
            if hook:
                sections.append(hook[:400])

        sections.append("")

        if agent_description and len(agent_description) > 400:
            body_lines = [
                l for l in agent_description.split("\n")
                if l.strip() and not l.strip().startswith("#")
                and not l.strip().startswith("0:")
                and not l.strip().startswith("00:")
            ]
            body = "\n".join(body_lines[1:6])
            if body.strip():
                sections.append(body.strip())
                sections.append("")

        if timestamps:
            sections.append("⏱️ VIDEO CHAPTERS:")
            for ts in timestamps:
                sections.append(f"{ts['time']} - {ts['label']}")
            sections.append("")

        _cta_by_domain = {
            "medical":       "🔔 Subscribe for accurate, evidence-based health content.\n"
                             "💬 Share your experience in the comments.\n"
                             "⚠️ Educational purposes only. Always consult a qualified healthcare professional.",
            "finance":       "🔔 Subscribe for honest personal finance content.\n"
                             "💬 What's your biggest money challenge? Comment below.\n"
                             "⚠️ Educational purposes only. Not financial advice.",
            "christian":     "🔔 Subscribe for faith-building content every week.\n"
                             "🙏 Share this with someone who needs encouragement.",
            "islamic":       "🔔 Subscribe for Islamic knowledge and reminders.\n"
                             "🤲 Share this for the benefit of others.",
            "buddhism":      "🔔 Subscribe for wisdom and mindfulness content.\n"
                             "☮️ Share your insight in the comments.",
            "spirituality":  "🔔 Subscribe for spiritual growth content.\n"
                             "✨ Share with someone on their journey.",
            "relationships": "🔔 Subscribe for real relationship advice.\n"
                             "💬 What resonated most? Tell us below.",
            "agriculture":   "🔔 Subscribe for practical farming tips.\n"
                             "🌱 Share with a fellow farmer.",
            "tech":          "🔔 Subscribe for plain-English tech content.\n"
                             "💬 What tech topic should we cover next?",
            "motivation":    "🔔 Subscribe for daily motivation.\n"
                             "💪 Share this with someone who needs it.",
        }
        sections.append(_cta_by_domain.get(domain,
            "🔔 Subscribe for more content like this.\n"
            "💬 Leave a comment with your biggest takeaway."
        ))
        sections.append("")
        sections.append(" ".join(hashtags[:10]))

        return "\n".join(sections)

    def _thumbnail_alignment_score(self, title: str, thumbnail_text: List[str]) -> float:
        if not thumbnail_text:
            return 0.5
        title_words = set(re.sub(r"[^a-z0-9]", " ", title.lower()).split())
        best = 0.0
        for option in thumbnail_text:
            opt_words = set(re.sub(r"[^a-z0-9]", " ", option.lower()).split())
            if not title_words:
                continue
            overlap = len(title_words & opt_words) / len(title_words)
            best = max(best, overlap)
        return min(best, 1.0)

    def _compute_seo_score(
        self,
        title: str,
        description: str,
        tags: List[str],
        keywords: List[str],
        hashtags: List[str],
        thumb_score: float,
        domain: str,
    ) -> float:
        score = 0.0

        if 20 <= len(title) <= 70:
            score += 10
        if re.search(r"\d+", title):
            score += 5
        if title and title[0].isupper():
            score += 5

        desc_len = len(description)
        if desc_len > 300:
            score += 8
        if desc_len > 700:
            score += 7
        if "00:00" in description:
            score += 5

        unique_tags = len(set(tags))
        if unique_tags >= 10:
            score += 8
        if unique_tags >= 20:
            score += 7

        if len(keywords) >= 10:
            score += 10
        if len(keywords) >= 20:
            score += 10

        if 5 <= len(hashtags) <= 15:
            score += 10

        score += thumb_score * 10

        tag_set = set(t.lower() for t in tags)
        if len(tag_set) == len(tags):
            score += 5

        return min(score, 100.0)

    def _bare_fallback(self, topic: str, agent_meta: Dict) -> Dict:
        return {
            "primary_title": agent_meta.get("title", topic),
            "alternative_titles": (agent_meta.get("titles") or [topic])[1:],
            "title_scores": [],
            "seo_description": agent_meta.get("description", ""),
            "timestamps": [{"time": "00:00", "seconds": 0, "label": "Introduction"}],
            "hashtags": [],
            "youtube_tags": agent_meta.get("tags", []),
            "search_keywords": [],
            "thumbnail_alignment_score": 0.5,
            "seo_score": 0.0,
            "domain": "general_viral",
            "subdomain": "",
            "semantic_entities": [],
        }