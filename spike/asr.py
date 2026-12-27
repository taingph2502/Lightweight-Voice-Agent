import json, time, sys, random, numpy as np, soundfile as sf, sherpa_onnx
from vi import *
sys.stdout.reconfigure(encoding="utf8")
def load(m, q):
    s = f".{q}" if q else ""; t0 = time.perf_counter()
    r = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"models/{m}/encoder{s}.onnx", decoder=f"models/{m}/decoder{s}.onnx",
        joiner=f"models/{m}/joiner{s}.onnx", tokens=f"models/{m}/tokens.txt", num_threads=4, decoding_method="modified_beam_search", max_active_paths=4)
    return r, time.perf_counter() - t0
rows = json.load(open("data/asr.json", encoding="utf8")); au = []
for r in rows:
    x, sr = sf.read(r["file"], dtype="float32"); au.append((x if x.ndim == 1 else x.mean(1), sr))
dur = sum(len(x) / sr for x, sr in au)
hyp, info = {}, {}
for name, m, q in [("A int8", "a", "int8"), ("B int8", "b", "int8"), ("B fp32", "b", ""), ("A fp32", "a", "")]:
    rec, lt = load(m, q); ts = []; out = []
    for x, sr in [au[0]] + au:
        s = rec.create_stream(); t0 = time.perf_counter(); s.accept_waveform(sr, x); rec.decode_stream(s); ts.append(time.perf_counter() - t0); out.append(norm(s.result.text))
    ts, hyp[name] = ts[1:], out[1:]; info[name] = f"load {lt:.1f}s RTF {sum(ts)/dur:.3f} p50 {np.median(ts)*1000:.0f}ms p95 {np.percentile(ts,95)*1000:.0f}ms"
hyp["A+B"] = [fuse(a, b) for a, b in zip(hyp["A int8"], hyp["B int8"])]
ref = [norm(r["text"]) for r in rows]
def has(h, t): return f" {' '.join(t)} " in f" {' '.join(h)} "
def score(n, idx):
    e = sum(align(ref[i], hyp[n][i])[0] for i in idx); w = sum(len(ref[i]) for i in idx)
    T_ = [(i, norm(t)) for i in idx for t in rows[i]["terms"].split(",") if t.strip()]
    return 100 * e / w, 100 * sum(has(hyp[n][i], t) for i, t in T_) / len(T_), len(T_)
print(f"{len(rows)} cau, {dur/60:.1f} phut")
for n in hyp:
    for sp in ("test", "hard"):
        idx = [i for i, r in enumerate(rows) if r["split"] == sp]
        print(f"{n:7} {sp} WER {score(n,idx)[0]:5.1f} term {score(n,idx)[1]:5.1f}% (n={score(n,idx)[2]})", info.get(n, "") if sp == "test" else "")
al = range(len(rows))
print("oracle A/B chon cau tot hon: WER %.1f" % (100 * sum(min(align(ref[i], hyp[n][i])[0] for n in ("A int8", "B int8")) for i in al) / sum(map(len, ref))))
def boot(n1, n2, k):
    rnd = random.Random(0); d = sorted((lambda ix: score(n1, ix)[k] - score(n2, ix)[k])([rnd.choice(al) for _ in al]) for _ in range(300)); return d[7], d[292]
E = {n: [align(ref[i], hyp[n][i])[0] for i in al] for n in hyp}; L = [len(x) for x in ref]
def bw(a, b):
    rnd = random.Random(0); d = []
    for _ in range(2000):
        ix = [rnd.choice(al) for _ in al]; d.append(100 * sum(E[a][i] - E[b][i] for i in ix) / sum(L[i] for i in ix))
    d.sort(); return f"{d[50]:.1f}..{d[1949]:.1f}"
for a, b in [("A int8", "B int8"), ("A+B", "B int8"), ("B int8", "B fp32")]: print(f"WER {a} - {b}: CI95 {bw(a,b)}")
for i in list(range(0, len(rows), 9)):
    print("\nREF", " ".join(ref[i]), "|", rows[i]["terms"]); [print(f"{n:7}", " ".join(hyp[n][i])) for n in ("A int8", "B int8", "A+B")]
json.dump({n: [" ".join(x) for x in h] for n, h in hyp.items()}, open("results/asr_hyp.json", "w", encoding="utf8"), ensure_ascii=False, indent=0)
