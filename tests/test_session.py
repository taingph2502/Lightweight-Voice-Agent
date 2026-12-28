import asyncio
import json
from dataclasses import replace

import numpy as np
import pytest
from fakes import FakeLlm, FakeRag, FakeTts

from agent.config import load_config
from agent.rag import Passage
from agent.session import AUDIO_HEADER, Session
from agent.vad import SpeechEnd, SpeechPause, SpeechResume, SpeechStart


class FakeVad:
    """Khung toàn số 1 nghĩa là hết câu."""

    resets = 0

    def feed(self, pcm):
        return [SpeechStart(), SpeechEnd(pcm)] if pcm.any() else []

    def reset(self):
        self.resets += 1


class FakeAsr:
    def __init__(self, text="xin chào"):
        self.text = text

    async def atranscribe(self, pcm, sr):
        return self.text


class FakeEngine:
    asr_error = "thiếu model"

    def __init__(self, tmp_path, llm=None, tts=None, asr=None, rag=None):
        cfg = load_config()
        self.cfg = replace(cfg, server=replace(cfg.server, timing_log=tmp_path / "t.jsonl", history_turns=2))
        self.llm, self.tts, self.asr = llm or FakeLlm(), tts or FakeTts(), asr
        self.rag = rag or FakeRag()
        self.vad = FakeVad()

    def new_vad(self):
        return self.vad


class Client:
    """Đóng vai trình duyệt: nhận tin, tự báo đã phát xong."""

    def __init__(self, engine, auto_played=True):
        self.log = []
        self.auto_played = auto_played
        self.session = Session(engine, self.on_json, self.on_bytes)

    async def on_json(self, msg):
        self.log.append(msg)
        if msg["type"] == "audio_end" and self.auto_played:
            asyncio.get_running_loop().call_soon(
                lambda: asyncio.ensure_future(self.session.on_message({"type": "played", "turn_id": msg["turn_id"]})))

    async def on_bytes(self, data):
        turn_id, rate = AUDIO_HEADER.unpack_from(data)
        self.log.append({"type": "audio", "turn_id": turn_id, "rate": rate, "said": data[8:].decode()})

    async def until(self, check):
        async with asyncio.timeout(2):
            while not check():  # noqa: ASYNC110
                await asyncio.sleep(0.005)

    def states(self):
        return [m["state"] for m in self.log if m["type"] == "state"]

    def of(self, kind):
        return [m for m in self.log if m["type"] == kind]


LOUD = np.ones(512, "<i2").tobytes()


def test_text_turn(tmp_path):
    async def main():
        c = Client(FakeEngine(tmp_path))
        await c.session.on_message({"type": "text", "text": " chào "})
        await c.until(lambda: c.states()[-1] == "idle")
        assert c.states() == ["thinking", "speaking", "idle"]
        assert [m["said"] for m in c.of("audio")] == ["Câu một.", "Câu hai.", "Câu ba."]
        assert {m["turn_id"] for m in c.log} == {1}
        record = json.loads((tmp_path / "t.jsonl").read_text(encoding="utf-8"))
        assert record["outcome"] == "ok"
        assert "chào" not in json.dumps(record, ensure_ascii=False)

    asyncio.run(main())


def test_stop_then_new_question(tmp_path):
    async def main():
        c = Client(FakeEngine(tmp_path, llm=FakeLlm(delay=0.02)))
        await c.session.on_message({"type": "text", "text": "một"})
        await c.until(lambda: c.of("audio"))
        await c.session.on_message({"type": "stop"})
        at_stop = len(c.log)
        assert [m["type"] for m in c.log[-2:]] == ["stopped", "state"]
        await asyncio.sleep(0.15)
        assert len(c.log) == at_stop  # im hẳn sau khi dừng
        await c.session.on_message({"type": "text", "text": "hai"})
        await c.until(lambda: c.states()[-1] == "idle")
        assert {m["turn_id"] for m in c.log[at_stop:]} == {2}
        outcomes = [json.loads(x)["outcome"] for x in (tmp_path / "t.jsonl").read_text().splitlines()]
        assert outcomes == ["cancelled", "ok"]

    asyncio.run(main())


def test_new_text_replaces_running_turn(tmp_path):
    async def main():
        c = Client(FakeEngine(tmp_path, llm=FakeLlm(delay=0.02)))
        await c.session.on_message({"type": "text", "text": "một"})
        await c.until(lambda: c.of("token"))
        await c.session.on_message({"type": "text", "text": "hai"})
        await c.until(lambda: c.states()[-1] == "idle")
        ids = [m["turn_id"] for m in c.log]
        assert ids == sorted(ids)

    asyncio.run(main())


def test_voice_is_half_duplex(tmp_path):
    async def main():
        engine = FakeEngine(tmp_path, asr=FakeAsr())
        c = Client(engine, auto_played=False)
        await c.session.on_audio(LOUD)  # mic chưa bật
        assert c.log == []
        await c.session.on_message({"type": "start"})
        await c.session.on_audio(LOUD)
        await c.until(lambda: c.of("audio_end"))
        await c.session.on_audio(LOUD)  # tiếng loa dội vào mic
        await asyncio.sleep(0.05)
        assert c.states() == ["listening", "thinking", "speaking"]  # chờ phát xong
        resets = engine.vad.resets
        await c.session.on_message({"type": "played", "turn_id": 99})
        await asyncio.sleep(0.02)
        assert c.states()[-1] == "speaking"
        await c.session.on_message({"type": "played", "turn_id": 1})
        await c.until(lambda: c.states()[-1] == "listening")
        assert engine.vad.resets == resets + 1
        assert [m["text"] for m in c.of("transcript")] == ["xin chào"]
        await c.session.on_message({"type": "mic_off"})
        assert c.states()[-1] == "idle"

    asyncio.run(main())


def test_empty_transcript_goes_back_to_listening(tmp_path):
    async def main():
        c = Client(FakeEngine(tmp_path, asr=FakeAsr("")))
        await c.session.on_message({"type": "start"})
        await c.session.on_audio(LOUD)
        await c.until(lambda: len(c.states()) == 3)
        assert c.states()[-1] == "listening"
        assert len(c.of("error")) == 1

    asyncio.run(main())


def test_sources_and_not_found(tmp_path):
    good, weak = Passage("a.md", "A", "x"), Passage("b.md", "B", "y")

    async def main():
        rag, llm = FakeRag([(0.9, good), (0.8, weak)]), FakeLlm()
        c = Client(FakeEngine(tmp_path, llm=llm, rag=rag))
        await c.session.on_message({"type": "text", "text": "một"})
        await c.until(lambda: c.states()[-1] == "idle")
        assert [s["file"] for s in c.of("sources")[0]["items"]] == ["a.md"]
        assert "A: x" in llm.calls[0][0][0]["content"]
        rag.hits = []  # không đoạn nào đạt ngưỡng: không gọi LLM
        await c.session.on_message({"type": "text", "text": "hai"})
        await c.until(lambda: c.states().count("idle") == 2)
        assert len(llm.calls) == 1
        assert len(c.of("sources")) == 1
        assert c.of("audio")[-1]["said"] == "Tôi không tìm thấy trong tài liệu."
        assert rag.queries == [("một", None), ("hai", "một")]

    asyncio.run(main())


def test_history_is_limited(tmp_path):
    async def main():
        llm = FakeLlm()
        c = Client(FakeEngine(tmp_path, llm=llm))
        for i in range(1, 5):
            await c.session.on_message({"type": "text", "text": f"câu {i}"})
            await c.until(lambda i=i: c.states().count("idle") == i)
        users = [m["content"] for m in llm.calls[-1][0] if m["role"] == "user"]
        assert users == ["câu 2", "câu 3", "câu 4"]

    asyncio.run(main())


@pytest.mark.parametrize("engine_args", [{"llm": FakeLlm(fail=True)}, {"tts": FakeTts(fail=True)}])
def test_service_failure_reports_and_recovers(tmp_path, engine_args):
    async def main():
        c = Client(FakeEngine(tmp_path, **engine_args))
        await c.session.on_message({"type": "text", "text": "chào"})
        await c.until(lambda: c.states()[-1] == "idle")
        assert len(c.of("error")) == 1

    asyncio.run(main())


def test_mic_without_model_and_bad_messages(tmp_path):
    async def main():
        c = Client(FakeEngine(tmp_path))
        await c.session.on_message({"type": "start"})
        assert "thiếu model" in c.of("error")[0]["message"]
        assert c.states() == ["idle"]
        await c.session.on_message({})
        assert len(c.of("error")) == 2

    asyncio.run(main())


class ScriptedVad(FakeVad):
    """Mỗi khung âm thanh ứng với một sự kiện định trước."""

    def __init__(self, *events):
        self.events = list(events)

    def feed(self, pcm):
        return [self.events.pop(0)]


def draft_client(tmp_path, *events, **parts):
    engine = FakeEngine(tmp_path, asr=FakeAsr(), rag=FakeRag([(0.9, Passage("a.md", "A", "x"))]), **parts)
    engine.vad = ScriptedVad(*events)
    return Client(engine), engine


FRAME = np.ones(512, "<i2").tobytes()
PCM = np.ones(16000, np.float32)


def test_answer_drafted_during_pause_is_used(tmp_path):
    client, engine = draft_client(tmp_path, SpeechPause(PCM), SpeechEnd(PCM))

    async def main():
        await client.session.on_message({"type": "start"})
        await client.session.on_audio(FRAME)
        await client.until(lambda: engine.llm.closed == 1)  # đã sinh xong chữ trong lúc chờ
        assert client.states() == ["listening"]  # nhưng chưa lộ gì ra ngoài
        assert engine.tts.said == []
        await client.session.on_audio(FRAME)
        await client.until(lambda: client.states()[-1] == "listening" and len(client.states()) > 1)

    asyncio.run(main())
    assert len(engine.llm.calls) == 1
    assert engine.tts.said == ["Câu một.", "Câu hai.", "Câu ba."]
    assert [m["items"] for m in client.log if m["type"] == "sources"] == [[{"file": "a.md", "heading": "A"}]]


def test_speaking_again_drops_the_draft(tmp_path):
    client, engine = draft_client(tmp_path, SpeechPause(PCM), SpeechResume(), SpeechEnd(PCM), llm=FakeLlm(delay=0.02))

    async def main():
        await client.session.on_message({"type": "start"})
        await client.session.on_audio(FRAME)
        await client.until(lambda: engine.llm.calls)
        await client.session.on_audio(FRAME)
        assert engine.llm.closed == 1  # bản nháp đã bị hủy hẳn
        assert client.states() == ["listening"]
        await client.session.on_audio(FRAME)
        await client.until(lambda: client.states()[-1] == "listening" and len(client.states()) > 1)

    asyncio.run(main())
    assert len(engine.llm.calls) == 2
    assert engine.tts.said == ["Câu một.", "Câu hai.", "Câu ba."]


def test_failed_draft_is_reported_once(tmp_path):
    client, engine = draft_client(tmp_path, SpeechPause(PCM), SpeechEnd(PCM), llm=FakeLlm(fail=True))

    async def main():
        await client.session.on_message({"type": "start"})
        await client.session.on_audio(FRAME)
        await client.session.on_audio(FRAME)
        await client.until(lambda: client.states()[-1] == "listening" and len(client.states()) > 1)

    asyncio.run(main())
    assert [m["message"] for m in client.log if m["type"] == "error"] == ["hỏng giữa chừng"]
