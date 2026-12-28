"""Tải các model đã ghim revision và kiểm SHA-256.

    uv run python scripts/download_models.py                    # tất cả
    uv run python scripts/download_models.py vad vietnote-int8  # chỉ phần cần để chạy trợ lý

File có sẵn trong spike/models và khớp SHA-256 thì dùng lại, không tải nữa.
"""

import argparse
import hashlib
import os
import shutil
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
SPIKE = ROOT / "spike" / "models"

VIETNOTE = "Kaisye/VietNote-Zipformer-78M-Streaming/resolve/250d1d7194f0f19daf9897ee9229a6f0d83f4bad/offline"
ZIPFORMER = ("csukuangfj2/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09"
             "/resolve/83e140db6d23fbb8480fd5fb868f74ab80e7092c")
BGE_M3 = "Xenova/bge-m3/resolve/4de13258303883538bd53b696b452bf8099f0858"
SILERO = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
VIETNOTE_TOKENS = "ddcb57e85bea2adaf7ffddaf3398ac3046eff16a44ca5b5f3d291f1558638e80"

# nhóm -> [(đường dẫn trong models/, nguồn, SHA-256)]; nguồn không có https:// là đường dẫn trên Hugging Face
GROUPS: dict[str, list[tuple[str, str, str]]] = {
    "vad": [
        ("silero_vad.onnx", SILERO, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    ],
    "vietnote-int8": [
        ("vietnote/int8/encoder.int8.onnx", f"{VIETNOTE}/int8/encoder.int8.onnx",
         "bc440fb01c57a5ed74c8aab81bcdc6eb85b328c8a3eb275c231c7d103e809101"),
        ("vietnote/int8/decoder.int8.onnx", f"{VIETNOTE}/int8/decoder.int8.onnx",
         "0fd78fc6dc39f1df63431e25c4f0ac2bdedce816e6ea5de6009f369be399221a"),
        ("vietnote/int8/joiner.int8.onnx", f"{VIETNOTE}/int8/joiner.int8.onnx",
         "5ab3c31a61a5d12f2820f2b966a25cc90a1189e150992beaed2b89a09c7b99c5"),
        ("vietnote/int8/tokens.txt", f"{VIETNOTE}/int8/tokens.txt", VIETNOTE_TOKENS),
    ],
    "vietnote-fp32": [
        ("vietnote/fp32/encoder.onnx", f"{VIETNOTE}/fp32/encoder.onnx",
         "639e9f692d8e4105d2e89f3b5cffc2c17ef7c8579e15123ad30a60320fb975ca"),
        ("vietnote/fp32/decoder.onnx", f"{VIETNOTE}/fp32/decoder.onnx",
         "87bd71bc46a58cc9770271b1b85821410a19a95a10d6f48dae68b8d73e9175d9"),
        ("vietnote/fp32/joiner.onnx", f"{VIETNOTE}/fp32/joiner.onnx",
         "d919ebf78fbb9dc333dd409e815d1ee56eedb5df5f86d4130967e53271dfa294"),
        ("vietnote/fp32/tokens.txt", f"{VIETNOTE}/fp32/tokens.txt", VIETNOTE_TOKENS),
    ],
    "zipformer": [
        ("zipformer-vi/encoder.int8.onnx", f"{ZIPFORMER}/encoder.int8.onnx",
         "8ef5286dd427eb108055c2ddc1982aa31e544706072d5ea228729292dacade68"),
        ("zipformer-vi/decoder.onnx", f"{ZIPFORMER}/decoder.onnx",
         "cf2aa385b82c9d5d40cd29c3188af52d0249b3b78f0d4b7eb84ad502d50c7e7f"),
        ("zipformer-vi/joiner.int8.onnx", f"{ZIPFORMER}/joiner.int8.onnx",
         "7311d2e17b810ecea515d79c71cc4668af8759256a06fa01d27047772320c821"),
        ("zipformer-vi/tokens.txt", f"{ZIPFORMER}/tokens.txt",
         "ca8171f8bbd516c050b627582f2125c8f5f1f6ed967ab41b0fa9aae2cf61b492"),
    ],
    "bge-m3": [
        ("bge-m3/model.onnx", f"{BGE_M3}/onnx/sentence_transformers_int8.onnx",
         "e5b42096865cef734247dd8c7a44e35d305b70ba0c3736758065e1cad50f6453"),
        ("bge-m3/tokenizer.json", f"{BGE_M3}/tokenizer.json",
         "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790"),
    ],
}


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(dest: Path, source: str, digest: str, reusable: dict[str, Path]) -> str:
    if dest.exists() and sha256(dest) == digest:
        return "đã có"
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.unlink(missing_ok=True)
    if local := reusable.get(digest):
        try:
            os.link(local, part)
        except OSError:
            shutil.copyfile(local, part)
        note = "dùng lại từ spike"
    else:
        url = source if source.startswith("https://") else f"https://huggingface.co/{source}"
        with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if (got := sha256(part)) != digest:
            part.unlink()
            raise RuntimeError(f"SHA-256 không khớp: {url}\n  cần {digest}\n  nhận {got}")
        note = "đã tải"
    os.replace(part, dest)
    return note


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("groups", nargs="*", help=f"nhóm cần tải: {', '.join(GROUPS)} (mặc định: tất cả)")
    names = parser.parse_args().groups or list(GROUPS)
    if unknown := set(names) - set(GROUPS):
        parser.error(f"không có nhóm: {', '.join(sorted(unknown))}")

    reusable = {sha256(p): p for p in SPIKE.rglob("*") if p.is_file()} if SPIKE.exists() else {}
    failed = 0
    with ThreadPoolExecutor(4) as pool:
        futures = [(rel, pool.submit(fetch, MODELS / rel, source, digest, reusable))
                   for name in names for rel, source, digest in GROUPS[name]]
        for rel, future in futures:
            try:
                note = future.result()
            except Exception as e:  # báo hết các file lỗi rồi mới thoát
                failed += 1
                note = f"LỖI: {e}"
            print(f"{rel:34} {note}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
