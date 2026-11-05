"""Cần model, Ollama và container TTS: uv run pytest -m integration"""

import asyncio
import subprocess
import sys

import numpy as np
import pytest
import soundfile as sf

from agent.config import ROOT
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
