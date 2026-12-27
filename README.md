# low-resource-voice-agent

Trợ lý giọng nói tiếng Việt chạy hoàn toàn trên một laptop 4 GB VRAM. Dự án portfolio, phi thương mại. Kế hoạch: [docs/PLAN.md](docs/PLAN.md).

**Tiến độ:** chặng 0 (khung dự án).

## Chuẩn bị

Cần `uv`, Docker Desktop và Ollama.

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8
ollama pull qwen3:1.7b
docker compose up -d tts
```

## Kiểm tra

```powershell
uv run pytest
uv run ruff check
```
