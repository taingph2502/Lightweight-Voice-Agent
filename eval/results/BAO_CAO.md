# Báo cáo đo kiểm

File này do `eval/report.py` sinh ra từ các file JSON cùng thư mục, đừng sửa tay.

## 1. Nhận dạng giọng nói

Trong ngoặc là khoảng tin cậy 95%, lấy mẫu lại theo câu. ViMedCSS test 1609 câu, 3,2 giờ; ViMedCSS hard 658 câu, 1,3 giờ; FLEURS vi 857 câu, 3,0 giờ.

![WER và tỷ lệ đúng thuật ngữ](asr.png)

| Model | WER ViMedCSS test | WER ViMedCSS hard | WER FLEURS vi | Thuật ngữ, test | Thuật ngữ, hard |
| --- | ---: | ---: | ---: | ---: | ---: |
| VietNote int8 (bản của tác giả) | 12,5% (11,9–13,1) | 18,9% (17,7–20,2) | 6,7% (6,1–7,4) | 71,1% (68,8–73,4) | 25,1% (21,9–28,1) |
| Zipformer-vi 30M int8 | 18,1% (17,4–18,8) | 22,9% (21,5–24,4) | 6,6% (6,0–7,1) | 25,3% (23,2–27,4) | 18,7% (16,0–21,6) |

- ViMedCSS test: WER của Zipformer-vi cao hơn so với VietNote, chênh +5,6 (+5,1 đến +6,0) điểm %.
- ViMedCSS hard: WER của Zipformer-vi cao hơn so với VietNote, chênh +4,0 (+3,2 đến +4,9) điểm %.
- FLEURS vi: WER của Zipformer-vi chưa thấy khác biệt rõ so với VietNote, chênh −0,2 (−0,7 đến +0,3) điểm %.

Số thuật ngữ được chấm trên số được gán nhãn: ViMedCSS test 1511/1690; ViMedCSS hard 710/758. Nhãn không xuất hiện nguyên văn trong câu chuẩn thì không chấm.

**Đọc các số này cho đúng:**

- VietNote có thể đã được huấn luyện trên ViMedCSS. Tỷ lệ đúng thuật ngữ của nó ở tập `test` chênh nhiều so với tập
  `hard`, còn Zipformer-vi chênh ít hơn nhiều. Vì vậy số ở `hard` đáng tin hơn số ở `test`.
- FLEURS có trong dữ liệu huấn luyện của cả hai model: VietNote ghi rõ là phần train, Zipformer-vi không nói phần nào. Ở
  đây đo phần test, nhưng cùng nguồn và cùng kiểu đọc, nên WER ở đó đẹp hơn khi gặp giọng mới.
- Một số clip ViMedCSS có vẻ bị cắt mất vài từ cuối so với câu chuẩn, làm WER của mọi model cao hơn thực tế.
- Đã bỏ 5 clip của tập `test` không có tiếng ngay từ bộ gốc (dài 0 giây hoặc toàn số 0).
- ViMedCSS chỉ có chủ đề y tế. Kết quả không nói trước được các từ như "wifi" hay "docker".

## 2. Lượng tử hóa

RTF là thời gian xử lý chia cho độ dài âm thanh, đo trên 99 clip (11,7 phút),
CPU, 4 luồng, các model chạy xen kẽ trên từng câu.

| Bản | Dung lượng (MB) | RTF | p50 (ms) | p95 (ms) | WER ViMedCSS test | WER ViMedCSS hard | WER FLEURS vi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| VietNote fp32 | 279 | 0,030 | 201 | 358 | 11,8% (11,3–12,5) | 17,9% (16,8–19,1) | 5,7% (5,2–6,2) |
| VietNote int8 (bản của tác giả) | 88 | 0,025 | 168 | 296 | 12,5% (11,9–13,1) | 18,9% (17,7–20,2) | 6,7% (6,1–7,4) |
| VietNote int8 tự nén, per-tensor | 88 | 0,025 | 168 | 299 | 75,8% (74,9–76,6) | 78,8% (77,5–80,0) | 82,5% (81,6–83,3) |
| VietNote int8 tự nén, per-channel | 88 | 0,026 | 170 | 301 | 12,5% (11,9–13,1) | 18,9% (17,7–20,2) | 6,7% (6,1–7,4) |

Mức tăng WER lớn nhất so với fp32 trong ba tập: per-tensor +76,8 điểm %; per-channel +1,0 điểm %.

Tác giả VietNote cảnh báo nén per-tensor làm hỏng bản *streaming*; phép đo này kiểm tra điều đó trên bản *offline*. Bản
per-channel dùng đúng cách nén của tác giả.

## 3. Tiếng ồn

300 câu ViMedCSS cố định, trộn tiếng ồn từ bộ DEMAND, nhận dạng bằng VietNote int8. Thay đổi được tính so với
bản sạch trên cùng các câu.

![WER khi có tiếng ồn](noise.png)

| Môi trường | SNR | WER | Thay đổi (điểm %) | Đúng thuật ngữ |
| --- | ---: | ---: | ---: | ---: |
| Sạch |  | 13,9% (12,5–15,5) |  | 54,8% (49,3–60,8) |
| Phòng khách | 20 dB | 14,5% (13,0–16,2) | +0,6 (+0,1 đến +1,1) | 53,5% (47,9–59,0) |
| Phòng khách | 10 dB | 15,1% (13,4–16,8) | +1,2 (+0,6 đến +1,9) | 52,1% (46,6–57,7) |
| Phòng khách | 5 dB | 16,9% (15,0–18,7) | +3,0 (+2,2 đến +3,8) | 49,8% (44,3–55,6) |
| Quán ăn | 20 dB | 15,2% (13,6–16,9) | +1,3 (+0,8 đến +1,9) | 52,8% (47,3–58,7) |
| Quán ăn | 10 dB | 17,4% (15,5–19,4) | +3,5 (+2,7 đến +4,4) | 51,5% (46,3–57,2) |
| Quán ăn | 5 dB | 21,0% (18,6–23,3) | +7,1 (+5,7 đến +8,4) | 46,9% (41,5–52,6) |
| Đường phố | 20 dB | 14,4% (12,9–16,0) | +0,5 (+0,1 đến +0,8) | 54,1% (48,5–59,9) |
| Đường phố | 10 dB | 15,2% (13,6–16,9) | +1,3 (+0,7 đến +1,8) | 52,1% (46,6–57,9) |
| Đường phố | 5 dB | 16,2% (14,4–18,1) | +2,3 (+1,5 đến +3,1) | 51,8% (46,2–57,9) |

SNR tính theo công suất trung bình của cả câu. Tiếng ồn được trộn bằng máy tính, không gồm tiếng vang hay giọng nói to lên
khi ở chỗ ồn.

## 4. Ngưỡng im lặng

Câu bị tính là cắt ngang khi VAD báo hết câu nhiều hơn một lần trong một clip. Câu ngắn (tối đa 5 giây): 300 câu, trung bình 4,1 giây; ViMedCSS: 300 câu, trung bình 7,2 giây; FLEURS vi: 300 câu, trung bình 12,6 giây.

![Tỷ lệ câu bị cắt ngang theo ngưỡng](endpoint.png)

| Ngưỡng (giây) | Câu ngắn (tối đa 5 giây) | ViMedCSS | FLEURS vi | Chờ p50 / p95 (giây) |
| --- | ---: | ---: | ---: | ---: |
| 0,2 | 38,5% (32,8–44,2) | 65,3% (59,7–70,3) | 80,3% (75,6–84,6) | 0,50 / 0,73 |
| 0,3 | 27,1% (22,1–32,4) | 48,0% (42,3–53,7) | 77,9% (72,9–82,3) | 0,60 / 0,82 |
| 0,4 | 16,7% (12,4–21,1) | 34,0% (28,7–39,3) | 73,6% (68,6–78,3) | 0,70 / 0,92 |
| 0,5 | 7,4% (4,3–10,7) | 21,7% (17,3–26,3) | 66,9% (61,2–71,9) | 0,79 / 1,02 |
| 0,6 | 5,0% (2,7–7,7) | 16,0% (12,0–20,3) | 57,5% (51,8–63,2) | 0,89 / 1,11 |
| 0,7 | 3,0% (1,3–5,0) | 11,7% (8,0–15,3) | 47,2% (41,5–52,8) | 0,98 / 1,21 |
| 0,8 | 2,3% (0,7–4,3) | 9,3% (6,0–12,7) | 36,5% (31,1–41,8) | 1,08 / 1,30 |
| 0,9 | 2,3% (0,7–4,3) | 8,0% (5,0–11,3) | 25,1% (20,4–29,8) | 1,21 / 1,43 |
| 1,0 | 2,3% (0,7–4,3) | 7,0% (4,3–10,0) | 20,4% (16,1–25,1) | 1,30 / 1,53 |

Thời gian chờ đo trên câu ngắn, từ khung cuối còn tiếng tới lúc VAD báo hết câu. Có tối đa 1 clip trong một ô bị VAD
bỏ sót hẳn, vì clip rỗng hoặc thu quá nhỏ; các clip đó không tính vào tỷ lệ.

Trợ lý đang dùng ngưỡng **0,7 giây**. Quy tắc chọn là ngưỡng nhỏ nhất cắt ngang không quá 5% câu ngắn;
theo số liệu này là 0,7 giây. Các clip là lời giảng và câu đọc, dài và nhiều chỗ nghỉ hơn câu hỏi cho
trợ lý, nên tỷ lệ tuyệt đối ở đây có thể cao hơn khi dùng thật. Điều đáng xem là đường cong giảm nhanh tới đâu.

## 5. Độ trễ cả hệ thống

Câu hỏi gửi theo thời gian thực qua WebSocket thật, tới máy chủ chạy trực tiếp trên Windows. GPU: NVIDIA GeForce RTX 3050 Ti Laptop GPU, 4096 MiB, 520 MiB trống lúc kết thúc phép đo. Ngưỡng im lặng 0,7 giây.

![Độ trễ theo khâu](latency.png)

| Khâu, p50 / p95 (ms) | Nhanh | Kỹ hơn |
| --- | ---: | ---: |
| Chờ hết câu, gửi nhận | 490 / 522 | 490 / 514 |
| Nghe (ASR) | 64 / 73 | 62 / 73 |
| Tìm tài liệu | 18 / 24 | 18 / 21 |
| LLM: chữ đầu | 244 / 331 | 914 / 1457 |
| LLM: đủ câu đầu | 178 / 308 | 849 / 1322 |
| Đọc (TTS) | 143 / 219 | 228 / 424 |
| **Tổng** | **1109 / 1287** | **2752 / 3594** |
| Số lượt (hỏng) | 40 (0) | 40 (0) |
| Phần model trên GPU | 100% | 50% |

Câu hỏi do TTS đọc, nên phép đo này chỉ nói về tốc độ, không nói về độ chính xác nghe. Số đo không gồm mic, loa, trình duyệt và mạng ngoài; dùng qua điện thoại sẽ chậm hơn.

Trợ lý bắt đầu nghe và soạn câu trả lời ngay khi im lặng 0,3 giây, nhưng chỉ phát sau khi đủ ngưỡng. Vì vậy các khâu của LLM ở bảng trên gồm cả phần chờ đủ ngưỡng còn lại.

## 6. Trả lời theo tài liệu

Bộ câu hỏi về quy định lao động do AI soạn, **chưa có người duyệt**: 170 câu một bước, 50 câu ngoài phạm vi,
80 câu nhiều bước (phải áp dụng quy định vào số liệu của người hỏi). Câu hỏi đưa vào bằng chữ, nên chưa tính lỗi nghe.

**Tìm tài liệu**, 1046 đoạn, lấy 3 đoạn, chạy CPU: đúng điều luật đứng đầu 77,1% (70,6–82,9); đúng điều luật có trong kết quả
92,9% (88,8–96,5), riêng câu nhiều bước 93,8% (87,5–98,8); ngưỡng điểm chặn được 44,0% (32,0–58,0) câu ngoài phạm vi, phần còn lại do LLM từ chối.

| Câu trả lời | Nhanh | Kỹ hơn |
| --- | ---: | ---: |
| Trả lời đúng | 80,6% (74,7–86,5) | 92,4% (88,2–95,9) |
| Từ chối nhầm câu có đáp án | 1,8% (0,0–4,1) | 2,4% (0,6–4,7) |
| Từ chối đúng câu ngoài phạm vi | 80,0% (68,0–90,0) | 94,0% (86,0–100,0) |
| Đúng câu nhiều bước | 16,2% (8,8–25,0) | 41,2% (30,0–52,5) |

Model 4B trả lời hơi khác nhau giữa các lần chạy, nên số câu đúng dao động vài câu.

Câu trả lời được chấm bằng từ khóa: có đủ con số hoặc cụm từ cần có là đúng. Cách này không bắt được phần nói thừa bị sai. Cách
xếp tài liệu vào prompt được chọn trên một nửa bộ câu hỏi này, nên số ở đây có thể hơi đẹp.
