"""Đường xử lý dùng chung cho CLI và máy chủ: chữ của người dùng -> chữ trả lời + âm thanh."""

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from vnasr.itn import spoken_to_digits

from agent.asr import Asr
from agent.config import Config
from agent.llm import Llm
from agent.text_vi import SentenceSplitter, clean
from agent.tts import Tts, TtsError
from agent.vad import Vad

SYSTEM = (
    "Bạn là trợ lý giọng nói tiếng Việt. Trả lời bằng tiếng Việt, tự nhiên, tối đa hai câu ngắn, "
    "không dùng markdown hay danh sách. Câu hỏi đến từ nhận dạng giọng nói nên có thể sai chính tả; "
    "nếu không hiểu thì hỏi lại."
)

OnToken = Callable[[str], Awaitable[None]]
OnAudio = Callable[[int, bytes], Awaitable[None]]


class Engine:
    """Các thành phần nạp một lần, dùng chung cho mọi phiên."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.asr: Asr | None = None
        self.asr_error = "đang nạp"
        llm = cfg.llm
        self.llm = Llm(llm.url, llm.modes, llm.num_ctx, llm.num_predict, llm.temperature, llm.keep_alive)
        self.tts = Tts(cfg.tts.host, cfg.tts.port, cfg.tts.voice)

    def load(self) -> None:
        """Nạp ASR và thử VAD. Lỗi được giữ lại cho /health, không làm sập máy chủ."""
        try:
            self.new_vad()
            self.asr = Asr(self.cfg.asr.model_dir, self.cfg.asr.num_threads)
        except (OSError, RuntimeError) as e:
            self.asr_error = f"thiếu hoặc hỏng model, chạy: uv run python scripts/download_models.py ({e})"

    def new_vad(self) -> Vad:
        v = self.cfg.vad
        return Vad(v.model, v.threshold, v.min_silence, v.min_speech, v.max_speech, v.pre_roll)


@dataclass
class Timing:
    """Thời gian từng khâu, tính bằng mili giây."""

    start: float = field(default_factory=time.perf_counter)
    ms: dict[str, int] = field(default_factory=dict)

    def mark(self, name: str) -> None:
        """Ghi lần đầu tiên sự kiện `name` xảy ra, tính từ đầu lượt."""
        self.ms.setdefault(name, round((time.perf_counter() - self.start) * 1000))


def heard_to_text(transcript: str) -> str:
    return spoken_to_digits(transcript)


def build_messages(history: Sequence[tuple[str, str]], text: str) -> list[dict[str, str]]:
    messages = [{"role": "system", "content": SYSTEM}]
    for user, assistant in history:
        messages += [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
    return [*messages, {"role": "user", "content": text}]


async def reply(llm: Llm, tts: Tts, messages: list[dict[str, str]], mode: str,
                on_token: OnToken, on_audio: OnAudio, timing: Timing) -> tuple[str, TtsError | None]:
    """Sinh câu trả lời và đọc từng câu ngay khi câu đó trọn vẹn.

    LLM và TTS chạy song song qua một hàng đợi, nên câu sau được đọc trong lúc câu trước đang phát mà vẫn đúng
    thứ tự. TTS hỏng thì vẫn trả đủ chữ, kèm lỗi.
    """
    sentences: asyncio.Queue[str | None] = asyncio.Queue()

    async def speak() -> TtsError | None:
        while (sentence := await sentences.get()) is not None:
            rate, pcm = 0, b""
            try:
                async with contextlib.aclosing(tts.synthesize(sentence)) as chunks:
                    async for rate, chunk in chunks:  # noqa: B007
                        pcm += chunk
            except TtsError as e:
                return e
            if pcm:
                # Gửi trọn câu: các mẩu 0,1 giây tới gần như cùng lúc, mà trình duyệt đổi tần số từng mẩu
                # riêng rẽ thì có thể nghe lách tách ở chỗ nối.
                timing.mark("first_audio")
                await on_audio(rate, pcm)
        return None

    splitter = SentenceSplitter()
    parts: list[str] = []
    speaker = asyncio.create_task(speak())
    try:
        async with contextlib.aclosing(llm.stream(messages, mode)) as tokens:
            async for token in tokens:
                timing.mark("first_token")
                parts.append(token)
                await on_token(token)
                for sentence in splitter.feed(token):
                    timing.mark("first_sentence")
                    sentences.put_nowait(sentence)
        for sentence in splitter.flush():
            timing.mark("first_sentence")
            sentences.put_nowait(sentence)
        timing.mark("llm_done")
        sentences.put_nowait(None)
        error = await speaker
    finally:
        speaker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await speaker
    return clean("".join(parts)), error
