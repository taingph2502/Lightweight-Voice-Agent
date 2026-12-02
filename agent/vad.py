"""Phát hiện đầu và cuối câu nói bằng Silero VAD (qua sherpa-onnx)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sherpa_onnx

RATE = 16000
FRAME = 512


@dataclass(frozen=True)
class SpeechStart:
    pass


@dataclass(frozen=True)
class SpeechPause:
    """Vừa ngừng nói, có thể là hết câu. Theo sau là SpeechResume hoặc SpeechEnd."""

    audio: np.ndarray


@dataclass(frozen=True)
class SpeechResume:
    pass


@dataclass(frozen=True)
class SpeechEnd:
    audio: np.ndarray  # float32, 16 kHz, gồm phần đệm trước


Event = SpeechStart | SpeechPause | SpeechResume | SpeechEnd


class Vad:
    """Mỗi phiên dùng một Vad riêng. `feed` nhận độ dài bất kỳ, tự gom thành khung 512 mẫu."""

    def __init__(self, model: Path, threshold: float = 0.5, min_silence: float = 0.6, min_speech: float = 0.25,
                 max_speech: float = 20.0, pre_roll: float = 0.3, early_silence: float = 0.0) -> None:
        """`early_silence` lớn hơn 0 thì báo thêm SpeechPause sau chừng ấy giây im lặng."""
        if not Path(model).is_file():  # sherpa-onnx thoát cả tiến trình khi thiếu file
            raise FileNotFoundError(model)

        def detector(silence: float) -> sherpa_onnx.VoiceActivityDetector:
            silero = sherpa_onnx.SileroVadModelConfig(
                model=str(model), threshold=threshold, min_silence_duration=silence,
                min_speech_duration=min_speech, window_size=FRAME, max_speech_duration=max_speech)
            config = sherpa_onnx.VadModelConfig(silero_vad=silero, sample_rate=RATE, num_threads=1)
            return sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=max_speech + 10)

        self._vad = detector(min_silence)
        self._early = detector(early_silence) if 0 < early_silence < min_silence else None
        self._pre = int(pre_roll * RATE)
        # Lúc chưa có tiếng chỉ cần giữ đủ phần đệm trước cộng đoạn VAD cần để xác nhận có tiếng.
        self._keep = self._pre + int((min_speech + 1.0) * RATE)
        self.reset()

    def reset(self) -> None:
        self._vad.reset()
        if self._early:
            self._early.reset()
        self._paused = False
        self._begin: int | None = None  # vị trí tuyệt đối của đầu câu đang nói
        self._pending = np.empty(0, np.float32)
        self._history = np.empty(0, np.float32)
        self._base = 0  # vị trí tuyệt đối của mẫu đầu trong _history
        self._speaking = False

    def feed(self, pcm: np.ndarray) -> list[Event]:
        events: list[Event] = []
        data = np.concatenate([self._pending, pcm.astype(np.float32, copy=False)])
        whole = len(data) // FRAME * FRAME
        self._pending = data[whole:]
        for i in range(0, whole, FRAME):
            self._step(data[i : i + FRAME], events)
        return events

    def _step(self, frame: np.ndarray, events: list) -> None:
        self._history = np.concatenate([self._history, frame])
        self._vad.accept_waveform(frame)
        if not self._speaking and self._vad.is_speech_detected():
            self._speaking = True
            self._begin = None
            events.append(SpeechStart())
        if self._early:
            self._step_early(frame, events)
        while not self._vad.empty():
            # Lấy tới mẫu hiện tại thay vì dừng ở cuối đoạn của VAD: giữ lại phụ âm cuối nói nhỏ.
            segment = self._vad.front
            begin = max(segment.start - self._pre - self._base, 0)
            self._vad.pop()
            events.append(SpeechEnd(self._history[begin:].copy()))
            self._speaking = self._paused = False
        if not self._speaking and len(self._history) > self._keep:
            drop = len(self._history) - self._keep
            self._history = self._history[drop:]
            self._base += drop

    def _step_early(self, frame: np.ndarray, events: list) -> None:
        self._early.accept_waveform(frame)
        if self._paused and self._speaking and self._early.is_speech_detected():
            self._paused = False
            events.append(SpeechResume())
        while not self._early.empty():
            if self._begin is None:  # các đoạn sau vẫn thuộc cùng một câu
                self._begin = self._early.front.start
            self._early.pop()
            if self._speaking:
                self._paused = True
                begin = max(self._begin - self._pre - self._base, 0)
                events.append(SpeechPause(self._history[begin:].copy()))
