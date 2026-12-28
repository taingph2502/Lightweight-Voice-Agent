"""Độ trễ cả hệ thống qua WebSocket thật, câu hỏi do TTS đọc và gửi theo thời gian thực.

    uv run python -m eval.run_latency [--limit 5] [--rounds 1]

Tự mở một máy chủ riêng ở cổng trống. Mốc 0 là lúc gửi mẫu cuối còn tiếng của câu hỏi; mốc cuối là lúc nhận byte âm
thanh đầu tiên của câu trả lời. Không gồm mic, loa và mạng ngoài. Câu hỏi do TTS đọc nên không dùng để nói về độ chính
xác nghe. Chạy riêng phép đo này, không chạy việc nặng khác cùng lúc.
"""

import argparse
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import time

import httpx
import numpy as np
import soundfile as sf
import soxr
import websockets

from agent.config import ROOT, load_config
from agent.llm import Llm
from agent.tts import Tts
from eval.common import save, utf8

VOICE = "thanh-phuong-viettel"  # khác giọng trả lời
RATE = 16000
FRAME = 512
AUDIO = ROOT / "data" / "cau_hoi_tts"
STAGES = ("asr", "rag", "first_token", "first_sentence", "first_audio")
STAGE_NAMES = ("asr", "rag", "llm_token", "llm_sentence", "tts")


async def spoken(tts: Tts, number: int, text: str) -> np.ndarray:
    """PCM16 16 kHz, đã bỏ im lặng ở cuối để mốc 0 đúng là lúc hết tiếng."""
    path = AUDIO / f"{number:02}.wav"
    if not path.exists():
        rate, pcm = 0, b""
        async for rate, chunk in tts.synthesize(text):  # noqa: B007
            pcm += chunk
        x = soxr.resample(np.frombuffer(pcm, "<i2").astype(np.float32) / 32768, rate, RATE)
        loud = np.flatnonzero(np.abs(x) > 0.01)
        path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(path, x[: loud[-1] + 1], RATE)
    return sf.read(path, dtype="int16")[0]


async def ask(ws, pcm: np.ndarray) -> dict:
    """Một lượt hỏi: vừa gửi âm thanh theo nhịp thật, vừa nhận trả lời."""
    padded = np.concatenate([pcm, np.zeros(FRAME * 100, np.int16)])
    speech_frames = -(-len(pcm) // FRAME)
    ended = first_audio = None
    row: dict = {}

    async def talk() -> None:
        nonlocal ended
        start = time.perf_counter()
        for i in range(len(padded) // FRAME):
            await asyncio.sleep(max(0.0, start + (i + 1) * FRAME / RATE - time.perf_counter()))
            await ws.send(padded[i * FRAME : (i + 1) * FRAME].tobytes())
            if i + 1 == speech_frames:
                ended = time.perf_counter()

    talking = asyncio.create_task(talk())
    try:
        async with asyncio.timeout(120):
            async for message in ws:
                if isinstance(message, bytes):
                    first_audio = first_audio or time.perf_counter()
                    continue
                m = json.loads(message)
                if m["type"] == "transcript":
                    row["heard"] = m["text"]
                    talking.cancel()
                elif m["type"] == "audio_end":
                    await ws.send(json.dumps({"type": "played", "turn_id": m["turn_id"]}))
                elif m["type"] == "timing":
                    row["ms"] = m["ms"]
                elif m["type"] == "error":
                    row["error"] = m["message"]
                elif m["type"] == "state" and m["state"] == "listening":
                    break
    finally:
        talking.cancel()
    if first_audio is None or ended is None:
        row.setdefault("error", "không có âm thanh trả lời")
    else:
        row["total_ms"] = (first_audio - ended) * 1000
    return row


def percentiles(values: list[float]) -> dict:
    return {"mean": float(np.mean(values)), "p50": float(np.percentile(values, 50)),
            "p95": float(np.percentile(values, 95)),
            "max": float(max(values)), "n": len(values)}


def summarize(rows: list[dict]) -> dict:
    good = [r for r in rows if "error" not in r]
    out: dict = {"turns": len(rows), "failed": len(rows) - len(good),
                 "total": percentiles([r["total_ms"] for r in good])}
    stages: dict[str, list[float]] = {}
    for r in good:
        previous = 0
        for stage, name in zip(STAGES, STAGE_NAMES, strict=True):
            if stage in r["ms"]:
                stages.setdefault(name, []).append(r["ms"][stage] - previous)
                previous = r["ms"][stage]
        # Phần còn lại: chờ hết câu, cộng thời gian gửi nhận.
        stages.setdefault("wait", []).append(r["total_ms"] - r["ms"]["first_audio"])
    return out | {"stages": {k: percentiles(v) for k, v in stages.items()}}


async def measure(args: argparse.Namespace, port: int) -> dict:
    cfg = load_config()
    tts = Tts(cfg.tts.host, cfg.tts.port, VOICE)
    cases = json.loads((ROOT / "tests/cau_hoi_tai_lieu.json").read_text(encoding="utf-8"))["cau_hoi"]
    questions = [await spoken(tts, i, c["hoi"]) for i, c in enumerate(cases)][: args.limit]
    llm = Llm(cfg.llm.url, cfg.llm.modes)
    out: dict = {"min_silence_ms": round(cfg.vad.min_silence * 1000),
                 "early_silence_ms": round(cfg.vad.early_silence * 1000), "modes": {}}
    async with asyncio.timeout(90), httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False) as http:
        while True:
            try:
                if (await http.get("/health")).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.5)
    for mode in args.modes:
        async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=None) as ws:
            await ws.send(json.dumps({"type": "mode", "mode": mode}))
            await ws.send(json.dumps({"type": "start"}))
            while json.loads(await ws.recv()).get("state") != "listening":
                pass
            await ask(ws, questions[0])  # lượt làm nóng, không tính
            rows = []
            for _ in range(args.rounds):
                for q in questions:
                    rows.append(await ask(ws, q))
                    print(f"{mode} {len(rows)}: {rows[-1].get('total_ms', 0):.0f} ms {rows[-1].get('error', '')}")
        health = await llm.health(mode)
        out["modes"][mode] = summarize(rows) | {
            "model": cfg.llm.modes[mode], "gpu_percent": health.get("gpu_percent")}
        t = out["modes"][mode]["total"]
        print(f"{mode}: p50 {t['p50']:.0f} ms, p95 {t['p95']:.0f} ms, {health['detail']}")
    await llm.close()
    return out


def main() -> None:
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=20, help="số câu hỏi")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--modes", nargs="+", default=["fast", "quality"], choices=["fast", "quality"])
    args = parser.parse_args()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = ROOT / "logs" / "eval-latency-server.log"
    log.parent.mkdir(exist_ok=True)
    with log.open("w", encoding="utf-8") as f:
        server = subprocess.Popen([sys.executable, "-m", "agent.server", "--port", str(port)], cwd=ROOT,
                                  env=os.environ | {"RAG_FOLDER": "tests/tai_lieu_mau"},  # khớp bộ câu hỏi đo
                                  stdout=f, stderr=subprocess.STDOUT)
        try:
            out = asyncio.run(measure(args, port))
        finally:
            server.terminate()
            server.wait()
    hardware = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
                              capture_output=True, text=True, check=False).stdout.strip()
    save("latency", out | {"gpu": re.sub(r"\s+", " ", hardware)})


if __name__ == "__main__":
    main()
