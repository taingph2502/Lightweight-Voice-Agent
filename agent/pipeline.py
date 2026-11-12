"""Đường xử lý dùng chung cho CLI và máy chủ: chữ của người dùng -> chữ trả lời + âm thanh."""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from vnasr.itn import spoken_to_digits

from agent.asr import Asr
from agent.config import Config
from agent.llm import Llm
from agent.rag import Embedder, Passage, Rag
from agent.text_vi import SentenceSplitter, clean
from agent.tts import Tts, TtsError
from agent.vad import Vad

SYSTEM = (
    "Bạn là trợ lý giọng nói tiếng Việt. Trả lời bằng tiếng Việt, tự nhiên, tối đa hai câu ngắn, "
    "không dùng markdown hay danh sách. Câu hỏi đến từ nhận dạng giọng nói nên có thể sai chính tả; "
    "nếu không hiểu thì hỏi lại."
)

RAG_SYSTEM = (
    "Bạn là trợ lý giọng nói tiếng Việt. Trả lời bằng tiếng Việt, tự nhiên, tối đa hai câu ngắn, "
    "không dùng markdown hay danh sách. Chỉ dùng thông tin trong TÀI LIỆU. Câu hỏi đến từ nhận dạng giọng nói nên "
    "có thể sai chính tả, hãy đoán theo tài liệu. Nếu tài liệu không có thông tin, chỉ nói: "
    "Tôi không tìm thấy trong tài liệu.\n\nTÀI LIỆU:\n"
)
NOT_FOUND = "Tôi không tìm thấy trong tài liệu."
SOURCE_MARGIN = 0.01  # chỉ nêu nguồn có điểm sát đoạn tốt nhất

OnToken = Callable[[str], Awaitable[None]]
OnAudio = Callable[[int, bytes], Awaitable[None]]


class RagError(RuntimeError):
    pass


class Engine:
    """Các thành phần nạp một lần, dùng chung cho mọi phiên."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.asr: Asr | None = None
        self.asr_error = "đang nạp"
        self.rag: Rag | None = None
        self.rag_error = "đang nạp"
        llm = cfg.llm
        self.llm = Llm(llm.url, llm.modes, llm.num_ctx, llm.num_predict, llm.temperature, llm.keep_alive)
        self.tts = Tts(cfg.tts.host, cfg.tts.port, cfg.tts.voice)

    def load(self) -> None:
        """Nạp ASR, thử VAD, đọc tài liệu. Lỗi được giữ lại cho /health, không làm sập máy chủ."""
        try:
            self.new_vad()
            self.asr = Asr(self.cfg.asr.model_dir, self.cfg.asr.num_threads)
        except (OSError, RuntimeError) as e:
            self.asr_error = f"thiếu hoặc hỏng model, chạy: uv run python scripts/download_models.py ({e})"
        r = self.cfg.rag
        try:
            self.rag = Rag(r.folder, Embedder(r.model_dir), r.cache, r.top_k, r.min_score)
        except Exception as e:  # onnxruntime có lớp lỗi riêng, không công khai
            self.rag_error = f"không đọc được tài liệu hoặc thiếu model e5 ({type(e).__name__}: {e})"

    def rag_health(self) -> dict:
        if self.rag is None:
            return {"ok": False, "detail": self.rag_error}
        count = len(self.rag.passages)
        return {"ok": True, "detail": f"{count} đoạn" if count else "không có tài liệu, trả lời tự do"}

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


def build_messages(history: Sequence[tuple[str, str]], text: str,
                   passages: Sequence[Passage] = ()) -> list[dict[str, str]]:
    system = RAG_SYSTEM + "\n\n".join(p.content for p in passages) if passages else SYSTEM
    messages = [{"role": "system", "content": system}]
    for user, assistant in history:
        messages += [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
    return [*messages, {"role": "user", "content": text}]


async def _fixed(text: str) -> AsyncIterator[str]:
    yield text


async def think(engine: Engine, history: Sequence[tuple[str, str]], question: str, mode: str,
                timing: Timing) -> tuple[AsyncIterator[str], list[Passage]]:
    """Tìm tài liệu rồi trả luồng chữ trả lời và các nguồn đã dùng. Không có tài liệu nào thì trả lời tự do."""
    if engine.rag is None:
        raise RagError(f"Chưa tra được tài liệu: {engine.rag_error}")
    if not engine.rag.passages:
        return engine.llm.stream(build_messages(history, question), mode), []
    previous = history[-1][0] if history else None
    hits = await asyncio.to_thread(engine.rag.search, question, previous)
    timing.mark("rag")
    if not hits:
        return _fixed(NOT_FOUND), []
    messages = build_messages(history, question, [p for _, p in hits])
    return engine.llm.stream(messages, mode), [p for score, p in hits if score >= hits[0][0] - SOURCE_MARGIN]


def refused(answer: str) -> bool:
    return "không tìm thấy" in answer.lower()


async def reply(tokens: AsyncIterator[str], tts: Tts, on_token: OnToken, on_audio: OnAudio,
                timing: Timing) -> tuple[str, TtsError | None]:
    """Nhận luồng chữ và đọc từng câu ngay khi câu đó trọn vẹn.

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
        async with contextlib.aclosing(tokens):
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
