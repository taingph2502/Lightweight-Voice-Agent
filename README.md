# low-resource-voice-agent

Trợ lý giọng nói tiếng Việt chạy hoàn toàn trên một laptop 4 GB VRAM: nghe, tìm trong tài liệu bạn đưa vào, rồi trả lời bằng giọng nói. Dùng được trên máy tính và điện thoại. Không gửi âm thanh hay câu hỏi lên dịch vụ đám mây nào.

Đây là dự án portfolio, phi thương mại. Trọng tâm là âm thanh và đo kiểm trung thực, gồm cả những thứ không chạy tốt.

![Giao diện: hỏi, trả lời kèm nguồn và thời gian phản hồi](docs/giao-dien.jpg)

## Cách hoạt động

```mermaid
flowchart LR
    M[Mic<br>16 kHz] --> V[Silero VAD<br>hết câu chưa?] --> A[VietNote ASR<br>int8, CPU] --> R[bge-m3<br>tìm tài liệu, CPU] --> L[Qwen3-1.7B<br>Ollama, GPU] --> S[Tách câu<br>làm sạch] --> T[NghiTTS<br>Wyoming, CPU] --> P[Loa]
```

- GPU chỉ dành cho LLM, mọi khâu khác chạy CPU, nên vừa trong 4 GB VRAM.
- Câu đầu được đọc ngay khi LLM viết xong câu đó; các câu sau được chuẩn bị trong lúc đang phát.
- Im lặng 0,3 giây là trợ lý đã soạn trước câu trả lời, đủ 0,7 giây mới phát. Bạn nói tiếp thì bản nháp bị bỏ.
- Mỗi lượt có số riêng. Bấm **Dừng** là hủy cả LLM lẫn giọng đọc, và trình duyệt bỏ mọi âm thanh của lượt cũ.
- Không đoạn tài liệu nào đủ liên quan thì trợ lý nói không tìm thấy, thay vì để model tự bịa.

## Kết quả đo

Đo trên laptop RTX 3050 Ti 4 GB, Ryzen 7 5800H. Trong ngoặc là khoảng tin cậy 95%. Bảng này do `eval/report.py` ghi; cách đo và các điều cần cẩn thận nằm trong [báo cáo đầy đủ](eval/results/BAO_CAO.md).

<!-- ket-qua: eval/report.py ghi -->
| Nhận dạng | VietNote int8 (đang dùng) | Zipformer-vi int8 |
| --- | ---: | ---: |
| WER, ViMedCSS test | 12,5% (11,9–13,1) | 18,1% (17,4–18,8) |
| WER, ViMedCSS hard | 18,9% (17,7–20,2) | 22,9% (21,5–24,4) |
| WER, FLEURS vi | 6,7% (6,1–7,4) | 6,6% (6,0–7,1) |
| Đúng thuật ngữ tiếng Anh, ViMedCSS test | 71,1% (68,8–73,4) | 25,3% (23,2–27,4) |
| Đúng thuật ngữ tiếng Anh, ViMedCSS hard | 25,1% (21,9–28,1) | 18,7% (16,0–21,6) |

| Từ lúc ngừng nói tới tiếng đầu tiên | p50 | p95 |
| --- | ---: | ---: |
| Nhanh | 1,11 giây | 1,29 giây |
| Kỹ hơn | 2,75 giây | 3,59 giây |

| Trả lời theo quy định lao động | Đúng | Từ chối đúng câu ngoài phạm vi | Đúng câu nhiều bước |
| --- | ---: | ---: | ---: |
| Nhanh | 80,6% (74,7–86,5) | 80,0% (68,0–90,0) | 15,0% (7,5–22,5) |
| Kỹ hơn | 92,4% (88,2–95,9) | 94,0% (86,0–100,0) | 41,2% (30,0–52,5) |

- Tiếng ồn quán ăn ở SNR 5 dB làm WER đổi +7,1 (+5,7 đến +8,4) điểm %.
- Ngưỡng im lặng 0,7 giây cắt ngang 3,0% (1,3–5,0) câu ngắn.
<!-- het-ket-qua -->

VietNote có thể đã được huấn luyện trên ViMedCSS, nên số ở tập `hard` đáng tin hơn tập `test`. Câu hỏi đo độ trễ do TTS đọc, không tính mic, loa và mạng ngoài.

## Đã thử và bỏ

- **Ghép hai model nhận dạng:** không có lợi rõ. Trên 100 câu thử, WER bản ghép bằng đúng bản chỉ dùng VietNote, và khoảng tin cậy của mức chênh chứa 0.
- **`qwen3:4b`:** lộ phần suy nghĩ bằng tiếng Anh dù đã tắt.
- **Tự nén int8 per-tensor:** model bỏ dở câu giữa chừng. Nén per-channel thì ổn.
- **Agent tự gọi công cụ tra cứu và máy tính (model 4B):** đúng 11/20 câu nhiều bước, không khá hơn khi không có công cụ (10–13/20 qua ba lần chạy). Mỗi lần gọi công cụ thêm khoảng 2 giây, và câu đơn giản lại hay bị sai. Lỗi nằm ở chỗ hiểu quy định, không phải ở phép tính.
- **Tự viết lại câu hỏi và tra lại khi không tìm thấy (model 4B):** không cứu được câu nào trong 85 câu có đáp án của bộ câu hỏi lúc đó, còn câu ngoài phạm vi có lúc phải chờ tới 15 giây.
- **Smart Turn v3 để đoán người dùng đã nói xong:** với tiếng Việt, model chấm "đã xong" cho 70–75% chỗ nghỉ giữa câu và chỉ 13 trên 20 câu hỏi đã trọn vẹn. Cùng thời gian chờ, nó cắt ngang gần như bằng VAD. Thay bằng cách soạn trước câu trả lời.
- **Hotword lấy từ tài liệu:** 100 cụm từ hay gặp trong tên điều luật không làm giảm lỗi nghe trên 260 câu hỏi do TTS đọc. Lỗi còn lại chủ yếu là mất số và nhầm từ thông thường, không phải thuật ngữ.
- **BM25 trộn với embedding, và reranker:** BM25 không giúp ổn định. Reranker tốt nhất thêm khoảng 1,4 giây mỗi câu trên CPU, trong khi đổi embedding từ e5-small sang bge-m3 cho mức cải thiện tương đương mà chỉ mất khoảng 20 ms.
- **Fine-tune bản 1,7B:** câu nhiều bước đúng 15% lên 34%, nhưng từ chối nhầm câu có đáp án tăng từ 2% lên 18%. Giữ model gốc ([chi tiết](docs/THU_NGHIEM.md)).
- **Đo thời gian chờ bằng chính VAD:** ra số đẹp nhưng sai, vì VAD tự báo điểm hết câu. Báo cáo dùng năng lượng âm thanh làm mốc độc lập.

## Giới hạn

- Từ tiếng Anh hay bị nghe sai, nhất là tên kỹ thuật. Trong lúc thử, "wifi" từng thành "ngoài phi", "docker" từng thành "dgcl".
- Chưa đo độ chính xác trên người dùng thật; mọi số nhận dạng đến từ bộ dữ liệu có sẵn, chủ yếu là lời giảng y tế và câu đọc.
- Không ngắt lời được bằng giọng nói: trợ lý không nghe trong lúc đang nghĩ hoặc nói.
- Nghỉ giữa câu lâu hơn ngưỡng im lặng thì câu bị cắt ngang.
- Máy đang chạy việc nặng thì trợ lý có thể khựng vài giây.
- Chế độ "Kỹ hơn" dùng model 4B, chỉ nằm một phần trên GPU nên chậm hơn nhiều.
- Trả lời theo quy định lao động vẫn có thể sai, nhất là ở chế độ "Nhanh" và với câu cần tính toán. Hãy mở nguồn được dẫn để kiểm tra.
- Lần chạy đầu với bộ tài liệu lao động phải lập chỉ mục vài phút; trong lúc đó trợ lý chưa trả lời được. Các lần sau dùng lại chỉ mục.
- Mỗi kết nối là một cuộc trò chuyện riêng, mất kết nối là quên các câu trước.

## Chuẩn bị

Cần `uv`, Docker Desktop và Ollama.

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8 bge-m3
ollama pull qwen3:1.7b
ollama pull hf.co/unsloth/Qwen3.5-4B-GGUF:Q4_K_M   # chỉ cần cho chế độ "Kỹ hơn"
```

## Chạy

```powershell
docker compose up -d --build
```

Mở http://localhost:8000. `/health` cho biết phần nào chưa sẵn sàng. Dừng bằng `docker compose down`.

Lượt bị dừng không được đưa vào lịch sử trò chuyện. Mỗi lượt được ghi thời gian từng khâu vào `logs/timing.jsonl` (trong container là volume `agent-logs`), không kèm nội dung hay âm thanh.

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

Điện thoại báo `DNS_PROBE_FINISHED_NXDOMAIN` thường là do Tailscale trên điện thoại đã tắt. Trên Xiaomi, nút dọn ứng dụng gần đây tắt luôn Tailscale: hãy khóa ứng dụng ở màn hình đó, bật Tự khởi động và để pin ở mức Không hạn chế.

Bật HTTPS Certificates sẽ đưa tên máy và tên mạng tailnet vào nhật ký chứng chỉ công khai; nội dung vẫn chỉ đi trong mạng Tailscale của bạn.

## Đổi tài liệu

Đặt file `.md` hoặc `.txt` (UTF-8) vào `tai_lieu/`, rồi trỏ `folder` trong mục `[rag]` của `config.toml` tới thư mục đó và khởi động lại. Không có đoạn nào đủ liên quan thì trợ lý nói "Tôi không tìm thấy trong tài liệu". Thư mục rỗng thì trợ lý trả lời tự do bằng kiến thức của model, dễ sai hơn.

### Quy định lao động

Bộ tài liệu chính là `tai_lieu/lao_dong/`: Bộ luật Lao động, Luật Bảo hiểm xã hội, Luật Việc làm và các nghị định 145/2020, 135/2020, 399/2026, lấy từ Công báo và tách theo điều. **Đây không phải tư vấn pháp lý.** Hiệu lực được rà soát ngày 28/12/2026:

- Mức lương tối thiểu trong bộ này áp dụng từ 01/01/2027.
- Từ 01/03/2027, các Luật 52/2026/QH16 và 53/2026/QH16 sửa ba luật trên. Phải cập nhật bộ tài liệu trước ngày đó.
- Nghị định 145/2020 chưa có bản hợp nhất, nên tên cơ quan và thẩm quyền có thể đã cũ.

Nguồn và những phần đã bỏ được ghi trong [nguon.json](tai_lieu/lao_dong/nguon.json). Tạo lại bằng lệnh dưới, cần `pdftotext` (có trong Git for Windows):

```powershell
uv run python scripts/build_luat.py
```

15 tài liệu mẫu trong `tests/tai_lieu_mau/` (văn phòng, thư viện, quán cà phê) và 20 câu hỏi trong `tests/cau_hoi_tai_lieu.json` do AI soạn, dùng cho CI và phép đo độ trễ.

## Phát triển

```powershell
docker compose -f compose.yaml -f compose.dev.yaml up -d tts
uv run python -m agent.server
uv run python -m agent.cli cau_hoi.wav out/tra_loi.wav
uv run ruff check
uv run pytest
uv run pytest -m integration   # cần model, Ollama và cổng giọng đọc của compose.dev.yaml
```

Mỗi lần push lên `main` hoặc mở pull request, GitHub Actions ([ci.yml](.github/workflows/ci.yml)) tự chạy `ruff`, `pytest` kèm model VAD và bge-m3, kiểm tra báo cáo khớp với số liệu JSON, rồi build Docker. Test tích hợp và phép đo độ trễ vẫn chạy trên laptop vì cần Ollama, giọng đọc và GPU.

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
uv run python -m eval.run_rag --modes fast quality   # cần Ollama
uv run python -m eval.report
```

## Giao thức WebSocket `/ws`

- Trình duyệt gửi: PCM16 16 kHz một kênh (nhị phân) và JSON `start`, `mic_off`, `stop`, `text`, `mode`, `played`.
- Máy chủ gửi JSON `state`, `speech`, `transcript`, `token`, `sources`, `audio_end`, `stopped`, `timing`, `error`; và âm thanh nhị phân gồm 8 byte đầu (`turn_id`, tần số lấy mẫu, uint32 little-endian) rồi tới PCM16.

## Tài liệu khác

- [docs/THU_NGHIEM.md](docs/THU_NGHIEM.md): các thử nghiệm, quyết định và dữ liệu fine-tune.
- [LICENSE](LICENSE): mã nguồn theo giấy phép MIT.
- [LICENSES.md](LICENSES.md): giấy phép của model, dữ liệu và phần mềm. Model nhận dạng giọng nói chỉ cho dùng phi thương mại.
