# Kế hoạch: low-resource-voice-agent

## Context

Dự án portfolio, phi thương mại: trợ lý giọng nói tiếng Việt chạy trên một laptop 4 GB VRAM (RTX 3050 Ti, Ryzen 7 5800H, 32 GB RAM, Windows 11), hiểu câu pha tiếng Anh, trả lời theo tài liệu người dùng đưa vào, dùng được trên máy tính và điện thoại. **Trọng tâm là âm thanh và đo kiểm trung thực**, không phải RAG.

Ý tưởng tham khảo từ `pheonix-delta/axiom-voice-agent`, nhưng viết mới hoàn toàn. Bản thử (`spike/`) đã chạy và chốt các quyết định sau.

| Đã đo (100 câu ViMedCSS, 20 câu hỏi, 8 câu TTS) | Kết quả | Quyết định |
|---|---|---|
| VietNote offline int8 | WER 19,1%, đúng thuật ngữ 44%, p50 ~0,15 s | ASR duy nhất |
| Zipformer-vi 30M | WER 22,8%, thuật ngữ 14% | Chỉ là mốc so sánh trong báo cáo |
| Ghép hai ASR | Không có lợi rõ (WER 19,1%; CI chứa 0) | Bỏ, ghi lại trong báo cáo |
| Qwen3-1.7B | 100% GPU, câu đầu 0,15 s, từ chối đúng 4/4 | Mặc định |
| Qwen3.5-4B (có sẵn trong Ollama) | 50% GPU, câu đầu 1,3 s | Chế độ `quality` |
| `qwen3:4b` | Lộ phần suy nghĩ tiếng Anh dù `think=false` | Không dùng |
| NghiTTS qua Wyoming | Âm đầu ~0,22 s | TTS |
| Cả chuỗi, chưa gồm VAD/trình duyệt/RAG | p50 0,4 s, max 0,64 s (6 câu do TTS đọc) | Mục tiêu 2 s là thực tế |

**Không làm:** bộ thuật ngữ, Dual ASR, Home Assistant, giao diện 3D, train model, nhiều người dùng, gọi công cụ, ngắt lời bằng giọng nói, chỉ số RAG trong báo cáo, thu âm giọng người dùng.

## Kiến trúc

```
Điện thoại (HTTPS, Tailscale Serve) / Máy tính (localhost:8000)
        │ WebSocket: PCM16 16 kHz lên; JSON + PCM xuống
AGENT:  VAD ─► ASR ─► RAG ─► LLM (stream) ─► tách câu/làm sạch ─► TTS (Wyoming)
```

- Agent: Python 3.12, FastAPI. Phát triển chạy trực tiếp bằng `uv`; bàn giao bằng `docker compose` (agent + `wyoming-vietnamese`). Ollama chạy trên Windows, agent gọi qua `OLLAMA_URL`.
- Chỉ publish `127.0.0.1:8000`; khi phát triển thêm `127.0.0.1:10300`. Không bind `0.0.0.0` trên host.
- GPU chỉ dành cho LLM; mọi khâu khác chạy CPU.
- Bán song công: bỏ qua mic khi đang nghĩ/nói. Có nút **Dừng**.
- Mỗi lượt có `turn_id`; Dừng sẽ hủy task và trình duyệt bỏ âm thanh mang `turn_id` cũ.

```
agent/    config.py server.py session.py vad.py asr.py text_vi.py llm.py rag.py tts.py
web/      index.html app.js worklet.js style.css
tai_lieu/ tài liệu mẫu, 3 lĩnh vực
eval/     data.py metrics.py run_asr.py run_noise.py quantize.py run_endpoint.py run_latency.py report.py results/
tests/    scripts/download_models.py  config.toml  compose.yaml  Dockerfile  README.md  docs/PLAN.md
```

**Tái sử dụng**
- `spike/vi.py`: `align`, `is_vi`; `spike/llm.py`: `chat`; `spike/tts.py`: `say`; `spike/asr.py`: nạp recognizer, bootstrap CI.
- Gói `vnasr` (`kaisye/vietnote-asr`, Apache-2.0, ghim commit): `normalize_text` để chấm WER thay vì tự viết, `itn` để đổi số chữ thành chữ số trước khi đưa vào LLM.
- `sherpa_onnx.VoiceActivityDetector` + `silero_vad.onnx`, không tự viết VAD.
- Hàm đo và agent **dùng chung** `agent/asr.py`, `agent/vad.py`, `agent/tts.py`.

## Các chặng

Mỗi chặng kết thúc bằng: test xanh, một commit cục bộ (không push), cập nhật README ngắn.

### Chặng 0: Nền
- `git init`, `pyproject.toml` (uv), `.gitignore` (models, data, .venv, wav), ruff + pytest.
- Chép kế hoạch này vào `docs/PLAN.md`. Giữ script và file `.txt` của `spike/`, bỏ qua model, data và wav.
- `scripts/download_models.py`: VietNote offline fp32 + int8, Zipformer-vi, Silero VAD, `multilingual-e5-small` (`onnx/model.onnx`, `tokenizer.json`); ghim revision, kiểm SHA-256, dùng lại file trong `spike/models` nếu khớp.
- `config.toml`: đường dẫn, model, giọng, ngưỡng VAD, `num_ctx`.

### Chặng 1: Lõi âm thanh không giao diện
- `vad.py`: nhận khung 512 mẫu, phát sự kiện `start`/`end(audio)`, đệm trước 300 ms, `min_silence` từ config (tạm 0,6 s).
- `asr.py`: `transcribe(pcm, sr) -> str`, thêm 0,5 s im lặng ở cuối, decode trong thread.
- `text_vi.py`: bỏ markdown/backtick; tách câu theo luồng, **không cắt** ở `.env`, `3.12`, `1.250.000`, `v.v.`; câu đầu quá dài thì cắt ở dấu phẩy.
- `llm.py`: stream Ollama, `think=false`, có hủy; lọc khối `<think>`; hai chế độ `fast`/`quality`.
- `tts.py`: client Wyoming, trả chunk, đóng kết nối khi hủy.
- Test: unit cho `text_vi` và VAD (âm thanh tổng hợp); test tích hợp đánh dấu `integration`.
- **Xong khi:** một file wav vào cho ra wav trả lời bằng CLI.

### Chặng 2: Web trên máy tính
- `session.py`: máy trạng thái `idle → listening → thinking → speaking`, 6 lượt lịch sử, TTS câu sau chạy song song khi câu trước đang phát, giữ đúng thứ tự.
- `server.py`: `/`, `/ws`, `/health` (báo rõ dịch vụ nào chưa sẵn sàng); kiểm tra `Origin` của WebSocket.
- Giao thức: client gửi PCM nhị phân và `{type: start|stop|text|played}`; server gửi `state`, `transcript`, `token`, `sources`, `audio` (kèm `turn_id`, `rate`), `error`, `timing`.
- `web/`: AudioWorklet resample về 16 kHz, `echoCancellation`, chat, nút mic, Dừng, ô gõ chữ. Thiết kế cho màn hình 375 px trước.
- Ghi thời gian từng khâu cho mỗi lượt vào JSONL (không lưu âm thanh, không lưu nội dung).
- **Điểm dừng để người dùng nói thử bằng mic thật.**

### Chặng 3: RAG tối thiểu
- `rag.py`: đọc `.md`/`.txt`, cắt đoạn ~200 từ theo tiêu đề, embedding e5 (`query:`/`passage:`), cosine bằng numpy, cache theo hash file; top 3 và ngưỡng điểm; không đạt ngưỡng thì trả "Tôi không tìm thấy trong tài liệu".
- Câu nối tiếp ("Thế còn tầng ba?"): ghép câu hỏi trước vào truy vấn tìm kiếm.
- Soạn ~15 tài liệu ngắn thuộc 3 lĩnh vực và ~20 câu hỏi (5 câu không có đáp án), ghi rõ do AI soạn. Không có chỉ số RAG trong báo cáo, chỉ test đơn giản.
- **Xong khi:** đổi thư mục tài liệu là đổi lĩnh vực mà không sửa code.

### Chặng 4: Đo kiểm âm thanh (trọng tâm)
Dữ liệu tải vào `data/` (bỏ qua bởi git): ViMedCSS `test` 1.614 + `hard` 658 câu (~2,7 GB), FLEURS vi test 857 câu (~0,55 GB), DEMAND 16 kHz 3 môi trường (~0,35 GB). Mọi script chạy tiếp được khi bị ngắt, có `--limit`, chạy nền nếu lâu, không chạy hai phép đo tốc độ cùng lúc.

1. **ASR:** VietNote và Zipformer-vi. WER, tỷ lệ đúng thuật ngữ (tách bằng `;` và `,`), báo riêng `test`/`hard`, CI 95% bootstrap theo câu.
2. **Lượng tử hóa:** từ fp32 tự nén int8 per-tensor và per-channel bằng `onnxruntime.quantization`; so dung lượng, RTF, WER với fp32 và bản int8 của tác giả. Cảnh báo của tác giả là về bản *streaming*; ở đây dùng bản *offline*, nên coi là giả thuyết.
3. **Tiếng ồn:** ~300 câu cố định, 3 môi trường × SNR 20/10/5 dB, so với bản sạch trên cùng câu.
4. **Ngưỡng im lặng:** 0,2–1,0 s; tỷ lệ câu bị cắt ngang so với thời gian chờ. Chọn ngưỡng mặc định từ số liệu này.
5. **Độ trễ cả hệ thống:** câu hỏi do TTS đọc, gửi qua WebSocket thật; p50/p95 từng khâu, cả `fast` lẫn `quality`.

`report.py` sinh bảng và biểu đồ từ JSON kết quả; **không gõ số bằng tay**.

**Phải ghi trong báo cáo:** VietNote có thể đã train trên ViMedCSS (đúng 65% thuật ngữ ở `test`, 25% ở `hard`, trong khi Zipformer 13%/16%); FLEURS có trong dữ liệu train của cả hai; clip ViMedCSS có vẻ mất vài từ cuối; ViMedCSS chỉ có chủ đề y tế; âm thanh TTS không dùng để công bố độ chính xác nghe.

### Chặng 5: Điện thoại và đóng gói
- `Dockerfile`, `compose.yaml`; Wyoming nằm trong mạng nội bộ; `host.docker.internal` cho Ollama.
- Hướng dẫn `tailscale serve`. **Người dùng tự cài và đăng nhập Tailscale**, rồi thử trên điện thoại thật.
- Xử lý iOS/Android: mở AudioContext bằng thao tác chạm, tự nối lại WebSocket, thông báo khi mất mic.

### Chặng 6: Báo cáo portfolio
- README: ảnh màn hình, sơ đồ, bảng kết quả, mục "Đã thử và bỏ" (Dual ASR, `qwen3:4b`), giới hạn, cách chạy lại phép đo.
- `LICENSES.md`: VietNote CC BY-NC-SA 4.0 (kèm câu ghi nguồn họ yêu cầu), Zipformer-vi CC BY-NC-ND 4.0 (không phát hành bản đã sửa), dataset, giọng NghiTTS. Không commit model, dataset hay bản nén.

### Chặng 7: Quy định lao động và chất lượng trả lời (28/12/2026)

Mỗi ý được thử nhanh trước, chỉ giữ khi số liệu tốt lên. Số cuối cùng nằm trong báo cáo; số dưới đây là của các lần thử.

| Ý tưởng | Kết quả thử | Quyết định |
|---|---|---|
| Cắt đoạn theo khoản, điểm, lặp lại câu dẫn | Hết lỗi trả lời sai số ngày nghỉ do mất câu dẫn | Giữ |
| bge-m3 thay e5-small | Điều đúng có trong ba đoạn đầu: 85,5% lên 91,8% | Giữ |
| Đặt đoạn khớp nhất sát câu hỏi | Bản 1,7B đúng 66% lên 79% | Giữ |
| Trộn BM25; reranker mMiniLM, gte | BM25 không ổn định; reranker tốt nhất thêm khoảng 1,4 giây | Bỏ |
| Agent 4B có công cụ tra cứu và máy tính | Câu nhiều bước 11/20, không công cụ 10–13/20; câu đơn giản kém đi | Bỏ |
| Viết lại câu hỏi và tra lại khi không tìm thấy | Không cứu được câu nào; câu ngoài phạm vi có lúc chờ tới 15 giây | Bỏ |
| Hotword từ tên điều luật | WER trên 260 câu hỏi do TTS đọc không đổi | Bỏ |
| Smart Turn v3 | Chấm "đã xong" cho 70–75% chỗ nghỉ giữa câu | Bỏ |
| Soạn trước câu trả lời từ 0,3 giây im lặng | Biết câu hỏi sớm hơn khoảng 0,38 giây; WER so với câu chuẩn không kém đi | Giữ |

Các lần thử trên dùng bộ câu hỏi đầu (85 câu một bước, 25 câu ngoài phạm vi, 20 câu nhiều bước). Sau đó bộ được mở rộng lên 170, 50 và 80 câu để chuẩn bị fine-tune, nên số trong báo cáo không so trực tiếp được với bảng này. Điều luật có trong trường `muc` của hai file câu hỏi được giữ riêng để đo, không dùng làm dữ liệu huấn luyện; các điều nhắc lại cùng nội dung ở văn bản khác cũng phải loại ra.

**Dữ liệu fine-tune cho bản 1,7B:** `uv run python -m finetune.build` ghi 1.408 mẫu hội thoại vào `data/finetune/`, prompt giống hệt lúc chạy thật.

| Loại | Số mẫu | Nguồn |
|---|---|---|
| Hỏi điều luật | 538 | 272 câu soạn từ các điều không dùng để đo, mỗi câu tối đa hai bản: viết đủ dấu câu và kiểu nhận dạng giọng nói |
| Vùng lương | 220 | Sinh từ phụ lục Nghị định 399, trừ các tỉnh có trong bộ đánh giá |
| Tính toán | 509 | 15 kiểu quy chế công ty hư cấu, số bốc ngẫu nhiên, đáp án do code tính |
| Phải từ chối | 141 (10%) | Câu như trên nhưng đoạn chứa đáp án bị lấy đi, và câu ngoài phạm vi; lấy ngẫu nhiên từ hơn 440 mẫu |

Câu hỏi và câu trả lời do Claude soạn, chưa có người duyệt. Test kiểm tra câu trích có thật trong điều luật, con số trong đáp án có trong đoạn nguồn, phép tính đúng và nguồn không trùng điều dành để đo. Phần còn lại mới được đọc theo mẫu ngẫu nhiên.

**Hai lần huấn luyện:** LoRA r=16 trên Qwen3-1.7B, Colab T4. Lần 1 dùng 1.710 mẫu (26% từ chối), giữ bản sau vòng 1 trong hai vòng. Lần 2 dùng 1.408 mẫu (10% từ chối), một vòng. Đo bằng bộ 300 câu, cùng laptop, cùng Q4_K_M; trong ngoặc là khoảng tin cậy 95%:

| | Gốc | Lần 1 | Lần 2 |
|---|---|---|---|
| Câu một bước trả lời đúng | 80,6% | 78,2% (72,4–84,1) | 75,9% (69,4–82,4) |
| Từ chối đúng câu ngoài phạm vi | 80,0% | 100% | 98,0% (94,0–100) |
| Từ chối nhầm câu có đáp án | 1,8% | 14,1% (8,8–19,4) | 18,2% (12,4–24,1) |
| Câu nhiều bước đúng | 15,0% | 28,8% (20,0–38,8) | 33,8% (23,8–43,8) |

Quyết định: giữ `qwen3:1.7b` gốc. Tính toán tốt hơn và gần như hết bịa với câu ngoài phạm vi, nhưng từ chối nhầm quá nhiều; 23 trong 31 câu bị từ chối nhầm ở lần 2 đã có đúng điều luật trong prompt. Giảm tỉ lệ mẫu từ chối không chữa được. Khả năng còn lại, chưa thử: mẫu "gần đúng nhưng thiếu đáp án" quá giống tình huống thật nên dạy model nghi ngờ cả đoạn đúng. Không chỉnh tiếp theo bộ 300 câu để điểm không bị đẹp giả; muốn thử nữa thì cần một bộ câu hỏi riêng để chọn cách làm.

## Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Từ tiếng Anh bị nghe sai ("wifi", "docker") | Báo cáo trung thực; xem lại khi có giọng thật ở chặng 2 |
| Qwen3-1.7B sai kiến thức chung | Trợ lý trả lời theo tài liệu là chính; nói rõ trong giao diện |
| VRAM trống thay đổi theo ứng dụng đang mở | `/health` cảnh báo khi model không nằm trọn trên GPU |
| Loa dội vào mic | Bán song công + `echoCancellation` |

## Quy tắc làm việc cho session thực thi

- Làm lần lượt từng chặng; dừng ở cuối chặng 2 và ở bước Tailscale để người dùng thử.
- Được phép: tải các model/dataset nêu trên, `git init`, commit cục bộ. Không push, không tạo repo từ xa, không đụng model Ollama có sẵn của người dùng.
- Trả lời bằng tiếng Việt, gọn, thẳng. Nêu rõ điều chưa kiểm chứng.

## Kiểm tra cuối

1. `uv run pytest` xanh; `uv run ruff check` sạch.
2. `docker compose up` rồi mở `http://localhost:8000`: `/health` xanh; dùng trình duyệt gửi câu gõ chữ, thấy câu trả lời, nguồn và âm thanh; bấm Dừng thì im và không phát tiếp câu cũ.
3. 10 lượt liên tiếp qua WebSocket bằng `run_latency.py` không treo; p50 đến âm đầu dưới 2 s ở chế độ `fast`.
4. Ngắt mạng sau khi đã tải model: vẫn hỏi đáp được trên localhost.
5. Người dùng xác nhận bằng mic thật trên máy tính và điện thoại.
6. Xóa `eval/results`, chạy lại với `--limit 20`, `report.py` sinh lại được báo cáo.
