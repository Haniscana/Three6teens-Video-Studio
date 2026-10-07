"""
Pixel-level relevance scoring with a small CLIP model on ONNX Runtime (CPU).

Replaces "do the topic words appear in the stock photo's tags?" with "does the
picture look like what we searched for?". Uses a quantised CLIP ViT-B/32 split
into an image encoder and a text encoder (both ONNX) plus the CLIP tokenizer
(HuggingFace `tokenizers`, a tiny Rust wheel — no torch, no transformers).

Score = sigmoid(SLOPE * (weighted positive cosine - PIVOT)), then reduced when a
negative prompt ("watermark", "collage", ...) matches better than the positives.
PIVOT / SLOPE / NEG_K are starting values for ViT-B/32 and MUST be checked on
your own images with verify_phase1.py (env: THUMB_CLIP_PIVOT, THUMB_CLIP_SLOPE,
THUMB_CLIP_NEG_K).

Never raises. If onnxruntime, tokenizers or a model file is missing,
available is False and score() returns {}.
"""
from __future__ import annotations

import logging
import math
import os
import threading
from collections import OrderedDict
from typing import Dict, List, Optional, Sequence, Tuple

try:
    import cv2
    import numpy as np
    _CV2_OK = True
except ImportError:
    _CV2_OK = False

try:
    from .model_assets import cpu_threads, get_model_path
except ImportError:  # flat layout
    from model_assets import cpu_threads, get_model_path  # type: ignore

logger = logging.getLogger(__name__)

_MEAN = (0.48145466, 0.4578275, 0.40821073)
_STD = (0.26862954, 0.26130258, 0.27577711)
_CTX_LEN = 77
_BATCH = 8
_CACHE_MAX = 512

PIVOT = float(os.getenv("THUMB_CLIP_PIVOT", "0.24"))
SLOPE = float(os.getenv("THUMB_CLIP_SLOPE", "45"))
NEG_K = float(os.getenv("THUMB_CLIP_NEG_K", "8"))
CONTRAST_PENALTY = float(os.getenv("THUMB_CLIP_CONTRAST_PENALTY", "0.4"))

DEFAULT_NEGATIVES = [
    "a watermark on a photo",
    "a photo with text overlay and captions",
    "a collage of many small photos",
    "a logo or icon on a plain background",
    "a blurry low quality photo",
    "an empty blank background",
]


def preprocess_bgr(bgr, size: int = 224):
    """BGR uint8 image -> float32 CHW tensor (resize short side, center crop, normalise)."""
    h, w = bgr.shape[:2]
    scale = size / float(min(h, w))
    nh, nw = max(size, int(round(h * scale))), max(size, int(round(w * scale)))
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    img = cv2.resize(bgr, (nw, nh), interpolation=interp)
    top, left = (nh - size) // 2, (nw - size) // 2
    img = img[top:top + size, left:left + size]
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb = (rgb - np.array(_MEAN, dtype=np.float32)) / np.array(_STD, dtype=np.float32)
    return np.ascontiguousarray(rgb.transpose(2, 0, 1), dtype=np.float32)


def _l2(x):
    n = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.maximum(n, 1e-8)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x))))


def _pick_embed_output(sess) -> Optional[str]:
    names = [o.name for o in sess.get_outputs()]
    for pref in ("image_embeds", "text_embeds"):
        if pref in names:
            return pref
    for n in names:
        if "embed" in n.lower():
            return n
    return None  # no projection output -> embeddings would not share a space


class ClipRelevance:
    def __init__(self, vision_path: Optional[str] = None, text_path: Optional[str] = None,
                 tokenizer_path: Optional[str] = None) -> None:
        self._paths = (vision_path, text_path, tokenizer_path)
        self._tried = False
        self._ready = False
        self._lock = threading.Lock()
        self._v = self._t = self._tok = None
        self._v_in = self._v_out = self._t_out = None
        self._size = 224
        self._t_inputs: List[str] = []
        self._text_cache: Dict[str, "np.ndarray"] = {}
        self._img_cache: "OrderedDict[tuple, np.ndarray]" = OrderedDict()

    # ── loading ───────────────────────────────────────────────────────────────
    def _load(self) -> None:
        with self._lock:
            if self._tried:
                return
            self._tried = True
            if not _CV2_OK:
                return
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer
                vp = self._paths[0] or get_model_path("clip_vision")
                tp = self._paths[1] or get_model_path("clip_text")
                kp = self._paths[2] or get_model_path("clip_tokenizer")
                if not (vp and tp and kp):
                    logger.info("ClipRelevance: model files unavailable -> keyword relevance")
                    return
                so = ort.SessionOptions()
                so.intra_op_num_threads = cpu_threads()
                so.inter_op_num_threads = 1
                so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                prov = ["CPUExecutionProvider"]
                self._v = ort.InferenceSession(vp, so, providers=prov)
                self._t = ort.InferenceSession(tp, so, providers=prov)
                self._v_out, self._t_out = _pick_embed_output(self._v), _pick_embed_output(self._t)
                if not self._v_out or not self._t_out:
                    logger.warning("ClipRelevance: ONNX models lack projection outputs; disabled")
                    self._v = self._t = None
                    return
                vin = self._v.get_inputs()[0]
                self._v_in = vin.name
                if len(vin.shape) == 4 and isinstance(vin.shape[2], int):
                    self._size = int(vin.shape[2])
                self._t_inputs = [i.name for i in self._t.get_inputs()]
                if not any("input_ids" in n for n in self._t_inputs):
                    logger.warning("ClipRelevance: unexpected text inputs %s; disabled", self._t_inputs)
                    self._v = self._t = None
                    return
                tok = Tokenizer.from_file(kp)
                pad_id = tok.token_to_id("<|endoftext|>") or 0
                tok.enable_truncation(max_length=_CTX_LEN)
                tok.enable_padding(length=_CTX_LEN, pad_id=pad_id, pad_token="<|endoftext|>")
                self._tok = tok
                self._ready = True
            except Exception as exc:
                logger.warning("ClipRelevance disabled: %s", exc)
                self._ready = False

    @property
    def available(self) -> bool:
        self._load()
        return self._ready

    # ── embeddings ────────────────────────────────────────────────────────────
    def _embed_text(self, texts: Sequence[str]):
        missing = [t for t in dict.fromkeys(texts) if t not in self._text_cache]
        if missing:
            enc = self._tok.encode_batch(list(missing))
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {}
            for n in self._t_inputs:
                if "input_ids" in n:
                    feed[n] = ids
                elif "attention_mask" in n:
                    feed[n] = mask
            out = self._t.run([self._t_out], feed)[0]
            out = _l2(np.asarray(out, dtype=np.float32).reshape(len(missing), -1))
            for t, v in zip(missing, out):
                self._text_cache[t] = v
        return np.stack([self._text_cache[t] for t in texts])

    @staticmethod
    def _key(path: str):
        try:
            st = os.stat(path)
            return (path, st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _embed_images(self, paths: Sequence[str]) -> Dict[str, "np.ndarray"]:
        result: Dict[str, "np.ndarray"] = {}
        todo: List[Tuple[str, tuple]] = []
        for p in paths:
            k = self._key(p)
            if k is None:
                continue
            if k in self._img_cache:
                self._img_cache.move_to_end(k)
                result[p] = self._img_cache[k]
            else:
                todo.append((p, k))
        for i in range(0, len(todo), _BATCH):
            chunk, tensors = [], []
            for p, k in todo[i:i + _BATCH]:
                bgr = cv2.imread(p)
                if bgr is None:
                    continue
                chunk.append((p, k))
                tensors.append(preprocess_bgr(bgr, self._size))
            if not tensors:
                continue
            try:
                out = self._v.run([self._v_out], {self._v_in: np.stack(tensors)})[0]
                vecs = _l2(np.asarray(out, dtype=np.float32).reshape(len(tensors), -1))
            except Exception:  # some exports are batch-1 only
                vecs = []
                for t in tensors:
                    o = self._v.run([self._v_out], {self._v_in: t[None]})[0]
                    vecs.append(_l2(np.asarray(o, dtype=np.float32).reshape(1, -1))[0])
            for (p, k), v in zip(chunk, vecs):
                self._img_cache[k] = v
                result[p] = v
                if len(self._img_cache) > _CACHE_MAX:
                    self._img_cache.popitem(last=False)
        return result

    # ── public ────────────────────────────────────────────────────────────────
    def score(self, paths: Sequence[str], positives: Sequence[Tuple[str, float]],
              negatives: Optional[Sequence[str]] = None,
              contrast: Optional[Sequence[str]] = None) -> Dict[str, Dict[str, float]]:
        """
        positives: [(prompt_text, weight), ...]  e.g. [("a stroke warning sign", .5), ...]
        Returns {path: {"relevance": 0..1, "pos": cos, "neg": cos}} for paths it could read.
        """
        if not paths or not positives or not self.available:
            return {}
        try:
            pos_texts = [f"a photo of {t.strip()}" for t, _ in positives if t and t.strip()]
            wts = np.array([w for (t, w) in positives if t and t.strip()], dtype=np.float32)
            if not pos_texts:
                return {}
            wts = wts / max(float(wts.sum()), 1e-6)
            neg_texts = list(negatives) if negatives is not None else DEFAULT_NEGATIVES
            tp = self._embed_text(pos_texts)
            tn = self._embed_text(neg_texts) if neg_texts else None
            tc = self._embed_text(list(contrast)) if contrast else None
            embs = self._embed_images(paths)
            out: Dict[str, Dict[str, float]] = {}
            for p, e in embs.items():
                pos_c = float((tp @ e) @ wts)
                neg_c = float((tn @ e).max()) if tn is not None else -1.0
                rel = _sigmoid((pos_c - PIVOT) * SLOPE)
                gap = neg_c - pos_c
                if gap > 0:
                    rel *= max(0.35, 1.0 - NEG_K * gap)
                if tc is not None and float((tc @ e).max()) > pos_c:
                    rel *= CONTRAST_PENALTY
                out[p] = {"relevance": round(rel, 3), "pos": round(pos_c, 4), "neg": round(neg_c, 4)}
            return out
        except Exception as exc:
            logger.warning("ClipRelevance.score failed: %s", exc)
            return {}
