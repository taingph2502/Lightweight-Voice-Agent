import asyncio
import time

import pytest
from fakes import FakeLlm, FakeTts

from agent.llm import LlmError
from agent.pipeline import Timing, build_messages, heard_to_text, reply
from agent.rag import Passage


def run(llm, tts, cancel_after=None):
    tokens, audio, timing = [], [], Timing()

    async def on_token(t):
        tokens.append(t)

    async def on_audio(rate, pcm):
        audio.append((time.perf_counter(), pcm.decode()))

    async def main():
        task = asyncio.create_task(reply(llm.stream([], "fast"), tts, on_token, on_audio, timing))
        if cancel_after is None:
            return await task
        await asyncio.sleep(cancel_after)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        count = len(audio)
        await asyncio.sleep(0.15)
        assert len(audio) == count  # không còn gì chạy ngầm
        assert len(asyncio.all_tasks()) == 1

    return asyncio.run(main()), tokens, [a for _, a in audio], timing


def test_audio_keeps_sentence_order():
    (answer, error), tokens, audio, timing = run(FakeLlm(), FakeTts(delay=0.01))
    assert error is None
    assert answer == "Câu một. Câu hai. Câu ba."
    assert audio == ["Câu một.", "Câu hai.", "Câu ba."]
    assert set(timing.ms) == {"first_token", "first_sentence", "first_audio", "llm_done"}


def test_first_sentence_is_spoken_before_llm_finishes():
    *_, timing = run(FakeLlm(delay=0.03), FakeTts())
    assert timing.ms["first_audio"] < timing.ms["llm_done"]


def test_tts_failure_still_returns_text():
    (answer, error), _, audio, _ = run(FakeLlm(), FakeTts(fail=True))
    assert answer == "Câu một. Câu hai. Câu ba."
    assert error is not None
    assert audio == []


def test_llm_failure_is_raised():
    with pytest.raises(LlmError):
        run(FakeLlm(fail=True), FakeTts())


def test_cancel_closes_everything():
    llm, tts = FakeLlm(delay=0.03), FakeTts(delay=0.05)
    run(llm, tts, cancel_after=0.1)
    assert llm.closed == 1
    assert tts.closed == len(tts.said)


def test_best_passage_is_closest_to_the_question():
    system = build_messages([], "c", [Passage("a.md", "", "nhất"), Passage("a.md", "", "nhì")])[0]["content"]
    assert system.endswith("nhì\n\nnhất")


def test_messages_and_numbers():
    messages = build_messages([("a", "b")], "c")
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert "2025" in heard_to_text("năm hai nghìn không trăm hai mươi lăm")
