"""Tải và giải nén dữ liệu đo vào data/ (git bỏ qua). Chạy lại thì làm tiếp từ chỗ dở.

    uv run python -m eval.data
"""

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import sys
import tarfile
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

from agent.config import ROOT

RATE = 16000
DATA = ROOT / "data"
RAW = DATA / "raw"
MEDCSS = ("https://huggingface.co/datasets/tensorxt/ViMedCSS/resolve/b6959a18a08739464733930a872e7125c03e6558/data/")
FLEURS = "https://huggingface.co/datasets/google/fleurs/resolve/70bb2e84b976b7e960aa89f1c648e09c59f894dd/data/vi_vn/"
DEMAND = "https://zenodo.org/api/records/1227121/files/{}/content"
# Clip hỏng ngay từ bộ gốc: dài 0 giây hoặc toàn số 0. Không có gì để nghe nên không chấm.
EMPTY = {"test/Med_CS-3077-5", "test/Med_CS-4072_1-13", "test/Med_CS-4770-2", "test/Med_CS-4819-2",
         "test/Med_CS-5081_1-1"}
NOISES = {"DLIVING": "phòng khách", "PCAFETER": "quán ăn", "STRAFFIC": "đường phố"}

# (file lưu, URL, thuật toán, mã kiểm); mã rỗng nghĩa là nguồn không công bố
FILES = [
    *((f"vimedcss/{name}.parquet", f"{MEDCSS}{name}.parquet", "sha256", digest) for name, digest in {
        "hard-00000-of-00002": "82c41d58472c81794465d7002f6c2dd2459cb04c62b02fce13c5bcdcee33c17f",
        "hard-00001-of-00002": "dcba6a4b102dc3e42c7195cb1c1742a976c30bcaccd7e53437d3793e72805e55",
        "test-00000-of-00005": "be4f3650414cdf7181a1348789349d555ba8cf25a2e588ff59bc24af49550369",
        "test-00001-of-00005": "c8774838bb5b28812e1e0f6dd6f20256d5073a6cc7b82a6277eeac8e31e58b72",
        "test-00002-of-00005": "bcd91d2bf99fad7cbbe8d8708c43c1f5206d2606f8f6963293dc6e403b45b07b",
        "test-00003-of-00005": "8cc20f58721a07682dba7abc05bcee9fd4742ecc6cc0f6b550dd4edfd0cd3fa7",
        "test-00004-of-00005": "6f073c4792ae4dc2fc94021be51e5ab5592499a1a241754bdbedb88d8f808062",
    }.items()),
    ("fleurs/test.tsv", FLEURS + "test.tsv", "sha256", ""),
    ("fleurs/test.tar.gz", FLEURS + "audio/test.tar.gz", "sha256",
     "b359261216ef14b8eea159abce794e270c2a0be903218cf1e1e8f7c7c1565b5c"),
    ("demand/DLIVING.zip", DEMAND.format("DLIVING_16k.zip"), "md5", "46741384d9e434a0bd8b3ec1830b6052"),
    ("demand/PCAFETER.zip", DEMAND.format("PCAFETER_16k.zip"), "md5", "99927d148128254141a9417d051510bb"),
    ("demand/STRAFFIC.zip", DEMAND.format("STRAFFIC_16k.zip"), "md5", "2efa87262f272bbf9ba578088e81939c"),
]


@dataclass(frozen=True)
class Clip:
    id: str
    split: str
    path: str  # tính từ data/
    text: str
    terms: list[str]
    seconds: float

    def audio(self) -> tuple[np.ndarray, int]:
        """Một kênh, 16 kHz như âm thanh agent nhận (ViMedCSS gốc là 44,1 kHz)."""
        x, sr = sf.read(DATA / self.path, dtype="float32", always_2d=True)
        x = np.ascontiguousarray(x.mean(axis=1))
        return (x if sr == RATE else soxr.resample(x, sr, RATE)), RATE


def digest(path: Path, algorithm: str) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, algorithm).hexdigest()


def download(name: str, url: str, algorithm: str, expected: str) -> None:
    dest = RAW / name
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(5):
        have = part.stat().st_size if part.exists() else 0
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(request, timeout=60) as r, part.open("ab" if r.status == 206 else "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            if not expected or digest(part, algorithm) == expected:
                part.replace(dest)
                print(f"đã tải {name}", flush=True)
                return
            part.unlink()
            error = "sai mã kiểm"
        except OSError as e:
            error = str(e)
        print(f"{name}: lần {attempt + 1} hỏng ({error}), thử lại", flush=True)
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"không tải được {name}")


def split_terms(raw: str) -> list[str]:
    return [t.strip() for t in re.split(r"[;,|]", raw or "") if t.strip()]


def write_manifest(name: str, clips: list[Clip]) -> None:
    path = DATA / name / "manifest.jsonl"
    path.write_text("".join(json.dumps(asdict(c), ensure_ascii=False) + "\n" for c in clips), encoding="utf-8")
    print(f"{name}: {len(clips)} câu, {sum(c.seconds for c in clips) / 3600:.2f} giờ", flush=True)


def prepare_vimedcss() -> None:
    import pyarrow.parquet as pq

    if (DATA / "vimedcss/manifest.jsonl").exists():
        return
    clips = []
    for parquet in sorted((RAW / "vimedcss").glob("*.parquet")):
        split = parquet.name.split("-")[0]
        (DATA / "vimedcss" / split).mkdir(parents=True, exist_ok=True)
        for batch in pq.ParquetFile(parquet).iter_batches(batch_size=32):
            for row in batch.to_pylist():
                blob = row["audio"]["bytes"]
                info = sf.info(io.BytesIO(blob))
                safe = re.sub(r"[^\w.-]", "_", str(row["segment_id"]))
                rel = f"vimedcss/{split}/{safe}.wav"
                (DATA / rel).write_bytes(blob)
                clips.append(Clip(f"{split}/{safe}", split, rel, row["segment_text"],
                                  split_terms(row["cs_terms_list"]), info.frames / info.samplerate))
    if len({c.id for c in clips}) != len(clips):
        raise RuntimeError("ViMedCSS có segment_id trùng nhau")
    write_manifest("vimedcss", clips)


def prepare_fleurs() -> None:
    if (DATA / "fleurs/manifest.jsonl").exists():
        return
    folder = DATA / "fleurs/wav"
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(RAW / "fleurs/test.tar.gz") as tar:
        for member in tar:
            if member.isfile() and member.name.endswith(".wav"):
                (folder / Path(member.name).name).write_bytes(tar.extractfile(member).read())
    clips = []
    with (RAW / "fleurs/test.tsv").open(encoding="utf-8", newline="") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            info = sf.info(folder / row[1])  # cột: id, file, câu gốc, câu chuẩn hóa, ...
            clips.append(Clip(Path(row[1]).stem, "fleurs", f"fleurs/wav/{row[1]}", row[2], [],
                              info.frames / info.samplerate))
    write_manifest("fleurs", clips)


def prepare_demand() -> None:
    for name in NOISES:
        dest = DATA / "demand" / f"{name}.wav"
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(RAW / f"demand/{name}.zip") as z:
            dest.write_bytes(z.read(f"{name}/ch01.wav"))
        print(f"demand: {name}", flush=True)


def load(name: str, limit: int | None = None) -> list[Clip]:
    """`limit` lấy mẫu trải đều theo từng tập con, luôn ra cùng một bộ."""
    path = DATA / name / "manifest.jsonl"
    if not path.exists():
        raise SystemExit(f"chưa có {path}, chạy: uv run python -m eval.data")
    clips = [Clip(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]
    if limit is not None and limit < len(clips):
        clips = [clips[i] for i in sorted({round(x) for x in np.linspace(0, len(clips) - 1, limit)})]
    return [c for c in clips if c.id not in EMPTY]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda f: download(*f), FILES))
    prepare_vimedcss()
    prepare_fleurs()
    prepare_demand()


if __name__ == "__main__":
    main()
