# low-resource-voice-agent

Trợ lý giọng nói tiếng Việt chạy hoàn toàn trên một laptop 4 GB VRAM, trả lời theo tài liệu bạn đưa vào. Dự án portfolio, phi thương mại. Kế hoạch: [docs/PLAN.md](docs/PLAN.md). Số đo: [eval/results/BAO_CAO.md](eval/results/BAO_CAO.md).

**Tiến độ:** chặng 5 (Docker và điện thoại); đang chờ thử trên điện thoại thật.

## Chuẩn bị

Cần `uv`, Docker Desktop và Ollama.

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8 e5
ollama pull qwen3:1.7b
```

## Chạy

```powershell
docker compose up -d --build
```

Mở http://localhost:8000. `/health` cho biết phần nào chưa sẵn sàng. Dừng bằng `docker compose down`.

Trợ lý không nghe trong lúc đang nghĩ hoặc đang nói; bấm **Dừng** để ngắt. Lượt bị dừng không được đưa vào lịch sử trò chuyện. Mỗi lượt được ghi thời gian từng khâu vào `logs/timing.jsonl` (trong container là volume `agent-logs`), không kèm nội dung hay âm thanh.

Cổng 8000 đang bận thì đặt `AGENT_PORT=8001` trong file `.env`.

## Dùng trên điện thoại

Trình duyệt chỉ cho dùng mic trên HTTPS, nên điện thoại đi qua [Tailscale](https://tailscale.com). Không mở cổng nào ra Internet.

1. Cài Tailscale trên máy tính và điện thoại, đăng nhập cùng một tài khoản.
2. Trong trang quản trị Tailscale, mục DNS, bật MagicDNS và HTTPS Certificates.
3. Trên máy tính, chạy lệnh dưới. Lệnh in ra địa chỉ dạng `https://ten-may.ten-mang.ts.net`.

   ```powershell
   tailscale serve --bg 8000
   ```

   Báo không tìm thấy lệnh `tailscale` thì mở cửa sổ PowerShell mới, vì cửa sổ mở trước khi cài chưa biết lệnh này.

4. Ghi tên máy đó (không có `https://`) vào file `.env` cạnh `compose.yaml`, rồi chạy lại `docker compose up -d`:

   ```
   ALLOWED_HOSTS=ten-may.ten-mang.ts.net
   ```

5. Mở địa chỉ `https://…` trên điện thoại. Tắt chia sẻ bằng `tailscale serve reset`.

Bật HTTPS Certificates sẽ đưa tên máy và tên mạng tailnet vào nhật ký chứng chỉ công khai; nội dung vẫn chỉ đi trong mạng Tailscale của bạn.

## Đổi tài liệu

Đặt file `.md` hoặc `.txt` (UTF-8) vào `tai_lieu/`, hoặc trỏ `folder` trong mục `[rag]` của `config.toml` tới một thư mục con như `tai_lieu/thu_vien`, rồi khởi động lại. Không có đoạn nào đủ liên quan thì trợ lý nói "Tôi không tìm thấy trong tài liệu". Thư mục rỗng thì trợ lý trả lời tự do bằng kiến thức của model, dễ sai hơn.

15 tài liệu mẫu trong `tai_lieu/` (văn phòng, thư viện, quán cà phê) và 20 câu hỏi trong `tests/cau_hoi_tai_lieu.json` do AI soạn để kiểm tra chức năng.

## Phát triển

```powershell
docker compose -f compose.yaml -f compose.dev.yaml up -d tts
uv run python -m agent.server
uv run python -m agent.cli cau_hoi.wav out/tra_loi.wav
uv run ruff check
uv run pytest
uv run pytest -m integration   # cần model, Ollama và cổng giọng đọc của compose.dev.yaml
```

## Chạy lại phép đo

Tải khoảng 3,5 GB dữ liệu vào `data/`. Các phép nhận dạng bị ngắt thì chạy lại sẽ làm tiếp; thêm `--limit 20` để chạy thử nhanh.

```powershell
uv run python scripts/download_models.py
uv run python -m eval.data
uv run python -m eval.quantize
uv run python -m eval.run_asr --models vietnote-int8 vietnote-fp32 vietnote-pt vietnote-pc zipformer
uv run python -m eval.run_noise
uv run python -m eval.run_endpoint
uv run python -m eval.run_latency   # cần Ollama và cổng giọng đọc của compose.dev.yaml
uv run python -m eval.report
```

## Giao thức WebSocket `/ws`

- Trình duyệt gửi: PCM16 16 kHz một kênh (nhị phân) và JSON `start`, `mic_off`, `stop`, `text`, `mode`, `played`.
- Máy chủ gửi JSON `state`, `speech`, `transcript`, `token`, `sources`, `audio_end`, `stopped`, `timing`, `error`; và âm thanh nhị phân gồm 8 byte đầu (`turn_id`, tần số lấy mẫu, uint32 little-endian) rồi tới PCM16.
