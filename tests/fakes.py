import asyncio

from agent.llm import LlmError
from agent.tts import TtsError


class FakeLlm:
    modes = {"fast": "gia", "quality": "gia-to"}

    def __init__(self, answer="Câu một. Câu hai. Câu ba.", delay=0.0, fail=False):
        self.answer, self.delay, self.fail = answer, delay, fail
        self.calls = []
        self.closed = 0

    async def stream(self, messages, mode):
        self.calls.append((messages, mode))
        try:
            for word in self.answer.split(" "):
                await asyncio.sleep(self.delay)
                yield word + " "
            if self.fail:
                raise LlmError("hỏng giữa chừng")
        finally:
            self.closed += 1

    async def health(self, mode):
        return {"ok": True, "detail": self.modes[mode]}


class FakeRag:
    def __init__(self, hits=(), passages=()):
        self.hits, self.passages = list(hits), list(passages) or [h[1] for h in hits]
        self.queries = []

    def search(self, question, previous=None):
        self.queries.append((question, previous))
        return self.hits


class FakeTts:
    def __init__(self, delay=0.0, fail=False):
        self.delay, self.fail = delay, fail
        self.said = []
        self.closed = 0

    async def synthesize(self, text):
        self.said.append(text)
        try:
            if self.fail:
                raise TtsError("tắt rồi")
            await asyncio.sleep(self.delay)
            yield 22050, text.encode()
        finally:
            self.closed += 1

    async def health(self):
        return {"ok": not self.fail, "detail": "giả"}
