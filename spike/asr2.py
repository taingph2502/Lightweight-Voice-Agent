"""Chay lai A/B int8, them 0.5s im lang o cuoi; cham lai voi tach thuat ngu dung."""
import json, re, random, sys, numpy as np, soundfile as sf, sherpa_onnx
from vi import *
sys.stdout.reconfigure(encoding="utf8")
rows = json.load(open("data/asr.json", encoding="utf8")); old = json.load(open("results/asr_hyp.json", encoding="utf8"))
H = {k: [x.split() for x in v] for k, v in old.items()}
au = []
for r in rows:
    x, sr = sf.read(r["file"], dtype="float32"); x = x if x.ndim == 1 else x.mean(1); au.append((np.concatenate([x, np.zeros(sr // 2, "float32")]), sr))
for n, m in (("A pad", "a"), ("B pad", "b")):
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"models/{m}/encoder.int8.onnx", decoder=f"models/{m}/decoder.int8.onnx", joiner=f"models/{m}/joiner.int8.onnx", tokens=f"models/{m}/tokens.txt", num_threads=6, decoding_method="modified_beam_search")
    H[n] = []
    for x, sr in au: s = rec.create_stream(); s.accept_waveform(sr, x); rec.decode_stream(s); H[n].append(norm(s.result.text))
H["A+B pad"] = [fuse(a, b) for a, b in zip(H["A pad"], H["B pad"])]
ref = [norm(r["text"]) for r in rows]; al = range(len(rows))
terms = [[norm(t) for t in re.split(r"[;,|]", r["terms"]) if t.strip()] for r in rows]
E = {n: [align(ref[i], H[n][i])[0] for i in al] for n in H}
K = {n: [sum(f" {' '.join(t)} " in f" {' '.join(H[n][i])} " for t in terms[i]) for i in al] for n in H}
S = {"test": range(50), "hard": range(50, 100), "all": al}
for n in H: print(f"{n:8}", " | ".join(f"{s} WER {100*sum(E[n][i] for i in ix)/sum(len(ref[i]) for i in ix):.1f} term {100*sum(K[n][i] for i in ix)/sum(len(terms[i]) for i in ix):.0f}% (n={sum(len(terms[i]) for i in ix)})" for s, ix in S.items()))
def ci(a, b):
    rnd = random.Random(0); w, t = [], []
    for _ in range(2000):
        ix = [rnd.choice(al) for _ in al]; w.append(100*sum(E[a][i]-E[b][i] for i in ix)/sum(len(ref[i]) for i in ix)); t.append(100*sum(K[a][i]-K[b][i] for i in ix)/sum(len(terms[i]) for i in ix))
    w.sort(); t.sort(); return f"WER {w[50]:+.1f}..{w[1949]:+.1f} | term {t[50]:+.0f}..{t[1949]:+.0f}"
for a, b in (("A pad","B pad"),("A+B pad","B pad"),("B pad","B int8"),("B int8","B fp32")): print(a, "-", b, ci(a, b))
print("oracle WER", round(100*sum(min(E['A pad'][i],E['B pad'][i]) for i in al)/sum(map(len,ref)),1))
for i in (9, 27, 54, 72): print("\nREF", rows[i]["text"], "\nB  ", " ".join(H["B int8"][i]), "\nB+ ", " ".join(H["B pad"][i]))
