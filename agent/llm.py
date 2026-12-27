"""Gọi Ollama theo luồng. Hủy task đang đọc là đóng kết nối, Ollama sẽ dừng sinh chữ."""

import json
from collections.abc import AsyncIterator

import httpx


class LlmError(RuntimeError):
    pass


class ThinkFilter:
    """Bỏ khối <think>…</think>, kể cả khi thẻ bị chia qua nhiều mẩu chữ."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self._buf = ""
        self._inside = False

    def feed(self, piece: str) -> str:
        self._buf += piece
        out = ""
        while True:
            tag = self.CLOSE if self._inside else self.OPEN
            head, found, rest = self._buf.partition(tag)
            if found:
                out += "" if self._inside else head
                self._buf = rest
                self._inside = not self._inside
                continue
            # Giữ lại phần đuôi có thể là nửa đầu của thẻ.
            keep = next((n for n in range(len(tag) - 1, 0, -1) if self._buf.endswith(tag[:n])), 0)
            cut = len(self._buf) - keep
            out += "" if self._inside else self._buf[:cut]
            self._buf = self._buf[cut:]
            return out

    def flush(self) -> str:
        out = "" if self._inside else self._buf
        self._buf = ""
        return out


class Llm:
    def __init__(self, url: str, modes: dict[str, str], num_ctx: int = 4096, num_predict: int = 200,
                 temperature: float = 0.0, keep_alive: str = "30m") -> None:
        self.modes = modes
        self._keep_alive = keep_alive
        self._options = {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": temperature}
        self._client = httpx.AsyncClient(base_url=url, timeout=httpx.Timeout(120, connect=3), trust_env=False)

    async def stream(self, messages: list[dict[str, str]], mode: str) -> AsyncIterator[str]:
        body = {"model": self.modes[mode], "messages": messages, "stream": True, "think": False,
                "keep_alive": self._keep_alive, "options": self._options}
        think = ThinkFilter()
        try:
            async with self._client.stream("POST", "/api/chat", json=body) as response:
                if response.status_code != 200:
                    detail = (await response.aread()).decode("utf-8", "replace")
                    raise LlmError(f"Ollama trả lỗi {response.status_code}: {detail[:200]}")
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise LlmError(f"Ollama báo lỗi: {data['error']}")
                    if text := think.feed(data["message"]["content"]):
                        yield text
        except httpx.HTTPError as e:
            raise LlmError(f"Không gọi được Ollama: {type(e).__name__}") from e
        if text := think.flush():
            yield text

    async def warm_up(self, mode: str) -> None:
        """Nạp sẵn model để lượt đầu không phải chờ."""
        async for _ in self.stream([{"role": "user", "content": "xin chào"}], mode):
            pass

    async def health(self, mode: str) -> dict:
        model = self.modes[mode]
        try:
            tags = (await self._client.get("/api/tags", timeout=3)).raise_for_status().json()["models"]
            loaded = (await self._client.get("/api/ps", timeout=3)).raise_for_status().json()["models"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            return {"ok": False, "detail": f"không gọi được Ollama ({type(e).__name__})"}
        if model not in {m["name"] for m in tags}:
            return {"ok": False, "detail": f"chưa có model, chạy: ollama pull {model}"}
        running = next((m for m in loaded if m["name"] == model), None)
        if running is None:
            return {"ok": True, "detail": f"{model}: chưa nạp, lượt đầu sẽ chậm"}
        gpu = round(100 * running["size_vram"] / running["size"]) if running["size"] else 0
        result = {"ok": True, "detail": f"{model}: {gpu}% trên GPU", "gpu_percent": gpu}
        if gpu < 100:
            result["warning"] = "model không nằm trọn trên GPU, trả lời sẽ chậm; hãy đóng bớt ứng dụng dùng GPU"
        return result

    async def close(self) -> None:
        await self._client.aclose()
