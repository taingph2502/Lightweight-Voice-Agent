"""Máy chủ web: uv run python -m agent.server"""

import argparse
import asyncio
import json
import logging
import sys
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from agent.config import ROOT, load_config
from agent.llm import LlmError
from agent.pipeline import Engine
from agent.session import Session

log = logging.getLogger("lrva")
WEB = ROOT / "web"


def origin_allowed(origin: str | None, host: str | None, allowed_hosts: tuple[str, ...]) -> bool:
    """Chặn trang web lạ mở WebSocket tới máy này. Chương trình không phải trình duyệt không gửi Origin."""
    if origin is None:
        return True
    parts = urlsplit(origin)
    return parts.hostname in allowed_hosts and parts.netloc == host


def create_app(engine: Engine | None = None) -> FastAPI:
    engine = engine or Engine(load_config())

    async def prepare() -> None:
        await asyncio.to_thread(engine.load)
        try:
            await engine.llm.warm_up(engine.cfg.llm.default_mode)
        except LlmError as e:
            log.warning("chưa nạp sẵn được LLM: %s", e)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(prepare())
        yield
        task.cancel()
        await asyncio.wait({task})
        await engine.llm.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def no_stale_files(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(WEB / "index.html")

    @app.get("/health")
    async def health() -> JSONResponse:
        asr = ({"ok": True, "detail": "sẵn sàng"} if engine.asr else {"ok": False, "detail": engine.asr_error})
        llm, tts = await asyncio.gather(engine.llm.health(engine.cfg.llm.default_mode), engine.tts.health())
        services = {"asr": asr, "rag": engine.rag_health(), "llm": llm, "tts": tts}
        ok = all(s["ok"] for s in services.values())
        return JSONResponse({"status": "ok" if ok else "degraded", "services": services}, 200 if ok else 503)

    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        headers = socket.headers
        if not origin_allowed(headers.get("origin"), headers.get("host"), engine.cfg.server.allowed_hosts):
            await socket.close(1008)
            return
        await socket.accept()
        session = Session(engine, socket.send_json, socket.send_bytes)
        try:
            while True:
                message = await socket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if (data := message.get("bytes")) is not None:
                    await session.on_audio(data)
                elif (text := message.get("text")) is not None:
                    try:
                        parsed = json.loads(text)
                    except ValueError:
                        parsed = None
                    await session.on_message(parsed if isinstance(parsed, dict) else {})
        except (WebSocketDisconnect, RuntimeError) as e:
            log.info("mất kết nối: %s", type(e).__name__)
        finally:
            await session.close()

    app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", line_buffering=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(), host=args.host, port=args.port, ws_max_size=1 << 20, log_config=None)


if __name__ == "__main__":
    main()
