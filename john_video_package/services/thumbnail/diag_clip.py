import sys
from clip_relevance import ClipRelevance, PIVOT, SLOPE, NEG_K
img = sys.argv[1]
c = ClipRelevance(); assert c.available, "CLIP not available"
prompts = ["nose anatomy", "anatomy of the nose", "the human nose", "a brain", "a human brain",
           "a heart", "lungs", "a human eye", "an ear", "teeth", "skin", "a kidney", "a liver", "a skull", "the spine"]
e = c._embed_images([img])[img]; t = c._embed_text([f"a photo of {p}" for p in prompts])
for p, s in sorted(zip(prompts, (t @ e).tolist()), key=lambda x: -x[1]): print(f"{s:.4f}  {p}")
print("pivot", PIVOT, "slope", SLOPE, "neg_k", NEG_K)
