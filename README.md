# low-resource-voice-agent

Trợ lý giọng nói tiếng Việt chạy hoàn toàn trên một laptop 4 GB VRAM. Dự án portfolio, phi thương mại. Kế hoạch: [docs/PLAN.md](docs/PLAN.md).

**Tiến độ:** chặng 1 (lõi âm thanh qua dòng lệnh).

## Chuẩn bị

Cần `uv`, Docker Desktop và Ollama.

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8
ollama pull qwen3:1.7b
docker compose up -d tts
```

## Dùng qua dòng lệnh

```powershell
uv run python -m agent.cli cau_hoi.wav out/tra_loi.wav
```

## Kiểm tra

```powershell
uv run pytest
uv run pytest -m integration   # cần model, Ollama và container giọng đọc
uv run ruff check
```
