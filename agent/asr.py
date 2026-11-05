"""Nhận dạng giọng nói bằng model transducer offline. Dùng chung cho agent và phần đo kiểm."""

import asyncio
from pathlib import Path

import numpy as np
import sherpa_onnx

TAIL_SILENCE = 0.5  # giây; thiếu đoạn này model hay bỏ từ cuối


def _find(model_dir: Path, part: str) -> str:
    files = sorted(model_dir.glob(f"{part}*.onnx"))
    if len(files) != 1:
        raise FileNotFoundError(f"cần đúng một file {part}*.onnx trong {model_dir}, thấy {len(files)}")
    return str(files[0])


class Asr:
    def __init__(self, model_dir: Path, num_threads: int = 4) -> None:
        tokens = model_dir / "tokens.txt"
        if not tokens.is_file():
            raise FileNotFoundError(tokens)
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=_find(model_dir, "encoder"), decoder=_find(model_dir, "decoder"),
            joiner=_find(model_dir, "joiner"), tokens=str(tokens), num_threads=num_threads,
            decoding_method="modified_beam_search", max_active_paths=4)

    def transcribe(self, pcm: np.ndarray, sr: int) -> str:
        """`pcm` là float32 một kênh trong khoảng [-1, 1]."""
        stream = self._recognizer.create_stream()
        stream.accept_waveform(sr, np.concatenate([pcm, np.zeros(int(sr * TAIL_SILENCE), np.float32)]))
        self._recognizer.decode_stream(stream)
        return stream.result.text.strip()

    async def atranscribe(self, pcm: np.ndarray, sr: int) -> str:
        return await asyncio.to_thread(self.transcribe, pcm, sr)
