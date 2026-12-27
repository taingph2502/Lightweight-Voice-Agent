"""Lay mau cau ViMedCSS (test + hard) qua API, bo cau co chu so."""
import json, random, re, time, urllib.request as u
from concurrent.futures import ThreadPoolExecutor
random.seed(0)
API = "https://datasets-server.huggingface.co/rows?dataset=tensorxt/ViMedCSS&config=default&split={}&offset={}&length=3"
def get(url):
    for k in range(5):
        try: return u.urlopen(url, timeout=30).read()
        except Exception as e: err = e; time.sleep(2 * (k + 1))
    raise err
def page(a):
    out = []
    for r in json.loads(get(API.format(*a)))["rows"]:
        r = r["row"]
        if re.search(r"\d", r["segment_text"]): continue
        f = f"data/{a[0]}_{r['segment_id']}.wav"
        open(f, "wb").write(get(r["audio"][0]["src"]))
        out.append(dict(file=f, split=a[0], text=r["segment_text"], terms=r["cs_terms_list"]))
    return out
jobs = [("test", o) for o in random.sample(range(0, 1610, 3), 24)] + [("hard", o) for o in random.sample(range(0, 654, 3), 24)]
with ThreadPoolExecutor(4) as ex: rows = [x for p in ex.map(page, jobs) for x in p]
t = [r for r in rows if r["split"] == "test"][:50]; h = [r for r in rows if r["split"] == "hard"][:50]
json.dump(t + h, open("data/asr.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)
print(len(t), len(h))
