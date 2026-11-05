import asyncio

import pytest

from agent.config import load_config
from agent.pipeline import Engine


@pytest.fixture(scope="session")
def engine():
    """Engine thật; chỉ dùng trong test đánh dấu integration."""
    e = Engine(load_config())
    e.load()
    assert e.asr is not None, e.asr_error
    return e


@pytest.fixture(scope="session")
def spoken(engine):
    """Câu hỏi do TTS đọc, float32 16 kHz."""
    import numpy as np

    async def say(text):
        return [c async for c in engine.tts.synthesize(text)]

    chunks = asyncio.run(say("Mật khẩu wifi khách lấy ở đâu?"))
    rate = chunks[0][0]
    x = np.frombuffer(b"".join(c for _, c in chunks), "<i2").astype(np.float32) / 32768
    return np.interp(np.arange(0, len(x), rate / 16000), np.arange(len(x)), x).astype(np.float32)
