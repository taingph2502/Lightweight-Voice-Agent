"""Một phiên trò chuyện: máy trạng thái idle → listening → thinking → speaking, độc lập với WebSocket."""

import asyncio
import json
import logging
import struct
import time
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path

import numpy as np

from agent.llm import LlmError
from agent.pipeline import Draft, Engine, RagError, Timing, refused, reply, think
from agent.vad import SpeechEnd, SpeechPause, SpeechResume, SpeechStart, Vad

log = logging.getLogger("lrva")

MAX_TEXT = 500
PLAYED_GRACE = 5.0  # giây chờ thêm trình duyệt báo đã phát xong, phòng khi tin đó không tới
AUDIO_HEADER = struct.Struct("<II")  # turn_id, tần số lấy mẫu; phần còn lại là PCM16 một kênh


class Session:
    def __init__(self, engine: Engine, send_json: Callable[[dict], Awaitable[None]],
                 send_bytes: Callable[[bytes], Awaitable[None]]) -> None:
        self._engine = engine
        self._send_json, self._send_bytes = send_json, send_bytes
        self._history: deque[tuple[str, str]] = deque(maxlen=engine.cfg.server.history_turns)
        self._mode = engine.cfg.llm.default_mode
        self._vad: Vad | None = None
        self._mic = False
        self._turn_id = 0
        self._task: asyncio.Task | None = None
        self._draft: Draft | None = None  # câu trả lời soạn trước, trong lúc chờ chắc là đã hết câu
        self._played = asyncio.Event()
        self.state = "idle"

    # ---- tin từ trình duyệt

    async def on_message(self, msg: dict) -> None:
        match msg.get("type"):
            case "start":
                await self._mic_on()
            case "mic_off":
                self._mic = False
                await self._drop_draft()
                if self.state == "listening":
                    await self._set_state("idle")
            case "stop":
                await self._cancel()
                await self._send_json({"type": "stopped", "turn_id": self._turn_id})
                await self._rest()
            case "text":
                if text := str(msg.get("text", "")).strip()[:MAX_TEXT]:
                    await self._begin(text)
            case "played":
                if msg.get("turn_id") == self._turn_id:
                    self._played.set()
            case "mode":
                if msg.get("mode") in self._engine.cfg.llm.modes:
                    await self._drop_draft()
                    self._mode = msg["mode"]
            case other:
                await self._error(f"tin không hợp lệ: {other!r}")

    async def on_audio(self, data: bytes) -> None:
        # Bán song công: chỉ nghe khi đang chờ người dùng nói.
        if self.state != "listening" or self._vad is None:
            return
        pcm = np.frombuffer(data, "<i2", count=len(data) // 2).astype(np.float32) / 32768
        for event in self._vad.feed(pcm):
            if isinstance(event, SpeechStart):
                await self._send_json({"type": "speech"})
            elif isinstance(event, SpeechPause):
                await self._drop_draft()
                self._draft = Draft(self._engine, event.audio, self._history, self._mode, early=True)
            elif isinstance(event, SpeechResume):
                await self._drop_draft()
            elif isinstance(event, SpeechEnd):
                await self._begin(event.audio)
                return

    async def close(self) -> None:
        await self._drop_draft()
        await self._cancel()

    # ---- trạng thái

    async def _set_state(self, state: str) -> None:
        self.state = state
        await self._send_json({"type": "state", "state": state, "turn_id": self._turn_id})

    async def _rest(self) -> None:
        """Về trạng thái nghỉ. VAD bắt đầu lại từ đầu để không dính âm thanh của lượt trước."""
        await self._drop_draft()
        if self._mic and self._vad is not None:
            self._vad.reset()
            await self._set_state("listening")
        else:
            await self._set_state("idle")

    async def _error(self, message: str) -> None:
        await self._send_json({"type": "error", "turn_id": self._turn_id, "message": message})

    async def _mic_on(self) -> None:
        if self._engine.asr is None:
            await self._error(f"Chưa nghe được: {self._engine.asr_error}")
            await self._set_state(self.state)
            return
        self._vad = self._vad or self._engine.new_vad()
        self._mic = True
        if self.state == "idle":
            await self._rest()

    # ---- một lượt

    async def _drop_draft(self) -> None:
        if draft := self._draft:
            self._draft = None
            await draft.cancel()

    async def _cancel(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.wait({self._task})
        self._task = None

    async def _begin(self, question: str | np.ndarray) -> None:
        await self._cancel()
        draft = None
        if isinstance(question, str):
            await self._drop_draft()
        else:
            draft, self._draft = self._draft or Draft(self._engine, question, self._history, self._mode), None
        self._turn_id += 1
        self._played.clear()
        await self._set_state("thinking")
        self._task = asyncio.create_task(self._run(draft or question, self._turn_id))

    async def _run(self, question: str | Draft, turn_id: int) -> None:
        draft = None if isinstance(question, str) else question
        timing = draft.timing if draft else Timing()
        record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "turn_id": turn_id, "mode": self._mode,
                  "source": "voice" if draft else "text", "outcome": "ok"}
        try:
            if draft:
                vad = self._engine.cfg.vad
                record["heard_s"] = round(draft.seconds, 2)
                record["vad_wait_ms"] = round((vad.early_silence if draft.early else vad.min_silence) * 1000)
                question = await draft.question()
            if question:
                await self._answer(question, turn_id, timing, record, draft)
            else:
                record["outcome"] = "empty"
                await self._error("Tôi chưa nghe rõ, bạn nói lại nhé.")
            await self._send_json({"type": "timing", "turn_id": turn_id, "ms": timing.ms,
                                   "vad_wait_ms": record.get("vad_wait_ms", 0)})
            await self._rest()
        except asyncio.CancelledError:
            record["outcome"] = "cancelled"
            raise
        except (LlmError, RagError) as e:
            record["outcome"] = "rag_error" if isinstance(e, RagError) else "llm_error"
            await self._error(str(e))
            await self._rest()
        except Exception:
            record["outcome"] = "error"
            log.exception("lượt %d hỏng", turn_id)
            await self._error("Có lỗi bên trong, xem log của máy chủ.")
            await self._rest()
        finally:
            if draft:
                await draft.cancel()
            write_record(self._engine.cfg.server.timing_log, record | {"ms": timing.ms})

    async def _answer(self, question: str, turn_id: int, timing: Timing, record: dict,
                      draft: Draft | None) -> None:
        await self._send_json({"type": "transcript", "turn_id": turn_id, "text": question})
        play_until = 0.0

        async def on_token(token: str) -> None:
            await self._send_json({"type": "token", "turn_id": turn_id, "text": token})

        async def on_audio(rate: int, pcm: bytes) -> None:
            nonlocal play_until
            if self.state != "speaking":
                await self._set_state("speaking")
            play_until = max(play_until, time.monotonic()) + len(pcm) / 2 / rate
            await self._send_bytes(AUDIO_HEADER.pack(turn_id, rate) + pcm)

        if draft:
            tokens, sources = draft.tokens(), None
        else:
            tokens, sources = await think(self._engine, self._history, question, self._mode, timing)
        answer, tts_error = await reply(tokens, self._engine.tts, on_token, on_audio, timing)
        if draft:
            sources = draft.sources
        if answer:
            self._history.append((question, answer))
            if sources and not refused(answer):
                await self._send_json({"type": "sources", "turn_id": turn_id,
                                       "items": [{"file": p.file, "heading": p.heading} for p in sources]})
        else:
            record["outcome"] = "empty_answer"
            await self._error("Model không trả lời, bạn hỏi lại nhé.")
        if tts_error:
            record["outcome"] = "tts_error"
            await self._error(f"Không đọc được câu trả lời: {tts_error}")
        await self._send_json({"type": "audio_end", "turn_id": turn_id})
        if play_until:
            try:
                await asyncio.wait_for(self._played.wait(), play_until - time.monotonic() + PLAYED_GRACE)
            except TimeoutError:
                log.warning("lượt %d: trình duyệt không báo đã phát xong", turn_id)


def write_record(path: Path, record: dict) -> None:
    """Ghi số đo, không ghi nội dung hay âm thanh."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as e:
        log.warning("không ghi được %s: %s", path, e)
