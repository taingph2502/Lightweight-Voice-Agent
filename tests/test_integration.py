"""Cần model, Ollama và container TTS: uv run pytest -m integration"""

import asyncio
import json
import subprocess
import sys

import httpx
import numpy as np
import pytest
import soundfile as sf
import uvicorn
import websockets

from agent.config import ROOT
from agent.rag import Embedder, Rag
from agent.server import create_app
from agent.vad import RATE, SpeechEnd

pytestmark = pytest.mark.integration


def test_vad_then_asr(engine, spoken):
    vad = engine.new_vad()
    z = np.zeros(RATE, np.float32)
    ends = [e for e in vad.feed(np.concatenate([z, spoken, z])) if isinstance(e, SpeechEnd)]
    assert len(ends) == 1
    text = asyncio.run(engine.asr.atranscribe(ends[0].audio, RATE)).lower()
    assert text.startswith("mật khẩu")
    assert text.endswith("ở đâu")


def test_cli_wav_to_wav(spoken, tmp_path):
    question, answer = tmp_path / "hoi.wav", tmp_path / "dap.wav"
    sf.write(question, spoken, RATE)
    r = subprocess.run([sys.executable, "-m", "agent.cli", str(question), str(answer)], cwd=ROOT,
                       capture_output=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert "mật khẩu" in r.stdout
    pcm, sr = sf.read(answer)
    assert len(pcm) / sr > 0.5
    assert np.abs(pcm).max() > 0.05


CASES = json.loads((ROOT / "tests/cau_hoi_tai_lieu.json").read_text(encoding="utf-8"))["cau_hoi"]


def test_rag_finds_the_right_file(engine):
    assert engine.rag is not None, engine.rag_error
    missed = [c["hoi"] for c in CASES
              if c["file"] and c["file"] not in [p.file for _, p in engine.rag.search(c["hoi"])]]
    assert missed == []


def test_rag_follow_up(engine):
    hits = engine.rag.search("Thế còn tầng ba?", "Máy in ở tầng hai bảo hành đến khi nào?")
    assert hits[0][1].file == "van_phong/may_in.md"


def test_changing_folder_changes_domain(engine):
    r = engine.cfg.rag
    library = Rag(r.folder / "thu_vien", Embedder(r.model_dir), r.cache, r.top_k, r.min_score)
    assert {p.file.split("/")[0] for p in library.passages} == {
        "gio_mo_cua.md", "muon_tra_sach.md", "the_ban_doc.md", "phong_tu_hoc.md", "may_tinh.md"}


def test_voice_over_real_websocket(spoken):
    z = np.zeros(RATE, np.float32)
    pcm = (np.concatenate([z, spoken, z]) * 32767).astype("<i2").tobytes()

    async def main():
        server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=0, log_config=None))
        serving = asyncio.create_task(server.serve())
        async with asyncio.timeout(60):
            while not server.started:  # noqa: ASYNC110
                await asyncio.sleep(0.05)
            host = f"127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
            async with httpx.AsyncClient(base_url=f"http://{host}") as http:
                while (await http.get("/health")).status_code != 200:  # noqa: ASYNC110
                    await asyncio.sleep(0.1)
            with pytest.raises(websockets.InvalidStatus):
                await websockets.connect(f"ws://{host}/ws", origin="http://evil.example")
            async with websockets.connect(f"ws://{host}/ws", origin=f"http://{host}") as ws:
                await ws.send(json.dumps({"type": "start"}))
                for i in range(0, len(pcm), 1024):
                    await ws.send(pcm[i : i + 1024])
                audio, text = 0, ""
                async for m in ws:
                    if isinstance(m, bytes):
                        audio += len(m) - 8
                        continue
                    m = json.loads(m)
                    if m["type"] == "transcript":
                        text = m["text"]
                    elif m["type"] == "audio_end":
                        await ws.send(json.dumps({"type": "played", "turn_id": m["turn_id"]}))
                    elif m["type"] == "state" and m["state"] == "listening" and m["turn_id"] == 1:
                        break
            server.should_exit = True
            await serving
        return audio, text

    audio, text = asyncio.run(main())
    assert text.startswith("mật khẩu")
    assert audio > 10000
