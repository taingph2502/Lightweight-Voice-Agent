"""Đưa một file wav câu hỏi vào, nhận file wav câu trả lời.

    uv run python -m agent.cli cau_hoi.wav tra_loi.wav
    uv run python -m agent.cli --text "Git là gì?" tra_loi.wav
"""

import argparse
import asyncio
import sys
import wave

import numpy as np
import soundfile as sf

from agent.config import load_config
from agent.llm import LlmError
from agent.pipeline import Engine, RagError, Timing, heard_to_text, refused, reply, think


async def run(args: argparse.Namespace) -> int:
    cfg = load_config()
    engine = Engine(cfg)
    chunks: list[bytes] = []
    rate = 0

    async def on_token(_: str) -> None:
        pass

    async def on_audio(r: int, pcm: bytes) -> None:
        nonlocal rate
        rate = r
        chunks.append(pcm)

    try:
        engine.load()
        if args.text:
            question, timing = args.text, Timing()
        else:
            if engine.asr is None:
                print(f"LỖI: {engine.asr_error}", file=sys.stderr)
                return 1
            pcm, sr = sf.read(args.files[0], dtype="float32", always_2d=True)
            timing = Timing()
            question = heard_to_text(await engine.asr.atranscribe(np.ascontiguousarray(pcm.mean(axis=1)), sr))
            timing.mark("asr")
        print(f"Hỏi : {question}", flush=True)
        if not question:
            print("LỖI: không nghe thấy lời nói trong file", file=sys.stderr)
            return 1
        tokens, sources = await think(engine, [], question, args.mode, timing)
        answer, tts_error = await reply(tokens, engine.tts, on_token, on_audio, timing)
    except (LlmError, RagError, OSError) as e:
        print(f"LỖI: {e}", file=sys.stderr)
        return 1
    finally:
        await engine.llm.close()
    if sources and not refused(answer):
        print("Nguồn: " + "; ".join(f"{p.file} ({p.heading})" for p in sources))
    print(f"Đáp : {answer}\nThời gian (ms, tính từ lúc nhận câu hỏi): {timing.ms}", flush=True)
    if tts_error or not chunks:
        print(f"LỖI: {tts_error or 'không có âm thanh trả lời'}", file=sys.stderr)
        return 1
    with wave.open(args.files[-1], "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(b"".join(chunks))
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", help="[wav câu hỏi] wav trả lời")
    parser.add_argument("--text", help="hỏi bằng chữ thay cho wav")
    parser.add_argument("--mode", choices=["fast", "quality"], default="fast")
    args = parser.parse_args()
    if len(args.files) != (1 if args.text else 2):
        parser.error("cần một wav vào và một wav ra (hoặc --text và một wav ra)")
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
