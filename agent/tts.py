"""Client Wyoming cho dịch vụ giọng đọc."""

import asyncio
from collections.abc import AsyncIterator

from wyoming.client import AsyncTcpClient
from wyoming.info import Describe, Info
from wyoming.tts import Synthesize, SynthesizeVoice


class TtsError(RuntimeError):
    pass


class Tts:
    def __init__(self, host: str, port: int, voice: str = "", timeout: float = 30.0) -> None:
        self._host, self._port, self._timeout = host, port, timeout
        self._voice = SynthesizeVoice(name=voice) if voice else None

    async def synthesize(self, text: str) -> AsyncIterator[tuple[int, bytes]]:
        """Trả từng cặp (tần số lấy mẫu, PCM16 một kênh). Hủy giữa chừng thì kết nối được đóng."""
        try:
            async with AsyncTcpClient(self._host, self._port) as client:
                await client.write_event(Synthesize(text=text, voice=self._voice).event())
                while True:
                    event = await asyncio.wait_for(client.read_event(), self._timeout)
                    if event is None:
                        raise TtsError("dịch vụ giọng đọc đóng kết nối giữa chừng")
                    if event.type == "error":
                        raise TtsError(f"dịch vụ giọng đọc báo lỗi: {event.data.get('text', '')}")
                    if event.type == "audio-chunk" and event.payload:
                        yield event.data["rate"], event.payload
                    if event.type == "audio-stop":
                        return
        except (OSError, TimeoutError) as e:
            raise TtsError(f"không gọi được dịch vụ giọng đọc ({type(e).__name__})") from e

    async def health(self) -> dict:
        try:
            async with asyncio.timeout(3), AsyncTcpClient(self._host, self._port) as client:
                await client.write_event(Describe().event())
                while (event := await client.read_event()) is not None:
                    if Info.is_type(event.type):
                        voices = [v.name for p in Info.from_event(event).tts for v in p.voices]
                        return {"ok": bool(voices), "detail": f"{len(voices)} giọng"}
        except (OSError, TimeoutError) as e:
            return {"ok": False, "detail": f"không gọi được, chạy: docker compose up -d tts ({type(e).__name__})"}
        return {"ok": False, "detail": "dịch vụ giọng đọc không trả thông tin"}
