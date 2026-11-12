# low-resource-voice-agent

Trợ lý giọng nói tiếng Việt chạy hoàn toàn trên một laptop 4 GB VRAM. Dự án portfolio, phi thương mại. Kế hoạch: [docs/PLAN.md](docs/PLAN.md).

**Tiến độ:** chặng 3 (trả lời theo tài liệu).

## Chuẩn bị

Cần `uv`, Docker Desktop và Ollama.

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8 e5
ollama pull qwen3:1.7b
docker compose up -d tts
```

## Chạy

```powershell
docker compose up -d tts
uv run python -m agent.server
```

Mở http://localhost:8000. `/health` cho biết phần nào chưa sẵn sàng. Thời gian từng khâu của mỗi lượt được ghi vào `logs/timing.jsonl`, không kèm nội dung hay âm thanh.

Trợ lý không nghe trong lúc đang nghĩ hoặc đang nói; bấm **Dừng** để ngắt. Lượt bị dừng không được đưa vào lịch sử trò chuyện.

## Đổi tài liệu

Đặt file `.md` hoặc `.txt` (UTF-8) vào một thư mục, trỏ `folder` trong mục `[rag]` của `config.toml` tới đó rồi khởi động lại. Không có đoạn nào đủ liên quan thì trợ lý nói "Tôi không tìm thấy trong tài liệu". Thư mục rỗng thì trợ lý trả lời tự do bằng kiến thức của model, dễ sai hơn.

15 tài liệu mẫu trong `tai_lieu/` (văn phòng, thư viện, quán cà phê) và 20 câu hỏi trong `tests/cau_hoi_tai_lieu.json` do AI soạn để kiểm tra chức năng.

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

## Giao thức WebSocket `/ws`

- Trình duyệt gửi: PCM16 16 kHz một kênh (nhị phân) và JSON `start`, `mic_off`, `stop`, `text`, `mode`, `played`.
- Máy chủ gửi JSON `state`, `speech`, `transcript`, `token`, `sources`, `audio_end`, `stopped`, `timing`, `error`; và âm thanh nhị phân gồm 8 byte đầu (`turn_id`, tần số lấy mẫu, uint32 little-endian) rồi tới PCM16.
