"""VAD chạy với model Silero thật (0,6 MB) và âm thanh tổng hợp giống nguyên âm."""

import numpy as np
import pytest

from agent.config import load_config
from agent.vad import RATE, SpeechEnd, SpeechPause, SpeechResume, SpeechStart, Vad

MODEL = load_config().vad.model
pytestmark = pytest.mark.skipif(not MODEL.exists(), reason="chưa tải silero_vad.onnx")


def silence(sec):
    return np.zeros(int(sec * RATE), np.float32)


def vowel(sec, f0=140):
    """Xung thanh môn qua ba bộ cộng hưởng, có lên xuống giọng để Silero coi là tiếng nói."""
    n = int(sec * RATE)
    t = np.arange(n) / RATE
    phase = np.cumsum(f0 * (1 + 0.1 * np.sin(2 * np.pi * 3 * t))) / RATE
    y = (np.diff(np.floor(phase), prepend=0) > 0).astype(float)
    for freq, width in ((700, 90), (1200, 110), (2600, 160)):
        r = np.exp(-np.pi * width / RATE)
        a = 2 * r * np.cos(2 * np.pi * freq / RATE)
        p = q = 0.0
        out = np.empty(n)
        for i in range(n):
            out[i] = v = y[i] + a * p - r * r * q
            p, q = v, p
        y = out
    y *= 0.55 + 0.45 * np.sin(2 * np.pi * 4 * t)
    return (0.3 * y / np.abs(y).max()).astype(np.float32)


def feed(vad, audio, size):
    return [e for i in range(0, len(audio), size) for e in vad.feed(audio[i : i + size])]


@pytest.mark.parametrize("size", [320, 512, 5000])
def test_one_utterance_with_pre_roll(size):
    speech = vowel(1.5)
    events = feed(Vad(MODEL), np.concatenate([silence(3), speech, silence(1.5)]), size)
    assert [type(e) for e in events] == [SpeechStart, SpeechEnd]
    audio = events[1].audio
    lead = np.flatnonzero(np.abs(audio) > 1e-3)[0] / RATE
    # Đệm trước đặt 0,3 giây, nhưng Silero nhận ra đầu tiếng trễ thêm tối đa khoảng 0,1 giây.
    assert 0.15 < lead < 0.6
    assert np.isclose(np.square(audio).sum(), np.square(speech).sum(), rtol=1e-3)  # không cắt mất tiếng nào


def test_two_utterances_do_not_leak_into_each_other():
    s = vowel(1.0)
    events = feed(Vad(MODEL), np.concatenate([silence(1), s, silence(2), s, silence(1)]), 512)
    ends = [e.audio for e in events if isinstance(e, SpeechEnd)]
    assert len(ends) == 2
    assert abs(len(ends[0]) - len(ends[1])) < 0.2 * RATE  # câu sau không dính phần câu trước


@pytest.mark.parametrize("level", [0.0, 0.005, 0.02, 0.05])
def test_silence_and_steady_noise_are_ignored(level):
    # Chỉ xét ồn đều. Ồn bật lên đột ngột sau im lặng tuyệt đối vẫn có thể bị Silero coi là tiếng nói.
    noise = np.random.default_rng(0).normal(0, level, RATE * 5).astype(np.float32)
    assert feed(Vad(MODEL), noise, 512) == []


def test_short_pause_is_reported_early_and_withdrawn():
    s = vowel(1.0)
    audio = np.concatenate([silence(1), s, silence(0.5), s, silence(1.5)])
    events = feed(Vad(MODEL, min_silence=0.7, early_silence=0.3), audio, 512)
    assert [type(e) for e in events] == [SpeechStart, SpeechPause, SpeechResume, SpeechPause, SpeechEnd]
    draft, final = events[3].audio, events[4].audio
    assert np.array_equal(final[: len(draft)], draft)  # cùng một câu, chỉ khác phần im lặng ở cuối
    assert np.abs(final[len(draft):]).max() < 1e-3


def test_reset_drops_half_an_utterance():
    vad = Vad(MODEL)
    assert feed(vad, np.concatenate([silence(1), vowel(1.0)]), 512)
    vad.reset()
    assert feed(vad, silence(2), 512) == []


def test_missing_model():
    with pytest.raises(FileNotFoundError):
        Vad("khong_co.onnx")
