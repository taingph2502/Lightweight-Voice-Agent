# Thử nghiệm và quyết định

Những gì đã thử để trợ lý trả lời tốt hơn, kèm số đo và lý do giữ hay bỏ. Số liệu chính thức nằm trong [báo cáo đo kiểm](../eval/results/BAO_CAO.md); danh sách rút gọn những thứ đã bỏ nằm trong [README](../README.md#đã-thử-và-bỏ).

## Đã giữ

| Ý tưởng | Kết quả thử |
|---|---|
| Cắt tài liệu theo khoản, điểm và lặp lại câu dẫn | Hết lỗi trả lời sai số ngày nghỉ do đoạn bị mất câu dẫn |
| Embedding bge-m3 thay e5-small | Điều đúng có trong ba đoạn đầu: 85,5% lên 91,8% |
| Đặt đoạn khớp nhất sát câu hỏi | Bản 1,7B đúng 66% lên 79% |
| Soạn trước câu trả lời từ 0,3 giây im lặng | Biết câu hỏi sớm hơn khoảng 0,38 giây; WER không kém đi |

Bốn số này đo trên bộ câu hỏi đầu (85 câu một bước, 25 câu ngoài phạm vi, 20 câu nhiều bước) nên không so trực tiếp được với báo cáo, vốn dùng bộ 300 câu.

## Fine-tune bản 1,7B: đã thử và bỏ

LoRA r=16 trên Qwen3-1.7B, chạy trên Colab T4 miễn phí, xuất GGUF Q4_K_M cho Ollama. Đo trên cùng laptop, cùng bộ 300 câu; trong ngoặc là khoảng tin cậy 95%.

| | Gốc | Lần 1: 1.710 mẫu, 26% từ chối | Lần 2: 1.408 mẫu, 10% từ chối |
|---|---|---|---|
| Câu một bước trả lời đúng | 80,6% | 78,2% (72,4–84,1) | 75,9% (69,4–82,4) |
| Từ chối nhầm câu có đáp án | 1,8% | 14,1% (8,8–19,4) | 18,2% (12,4–24,1) |
| Từ chối đúng câu ngoài phạm vi | 80,0% | 100% | 98,0% (94,0–100) |
| Câu nhiều bước đúng | 15,0% | 28,8% (20,0–38,8) | 33,8% (23,8–43,8) |

Model tính toán tốt hơn và gần như hết bịa với câu ngoài phạm vi, nhưng từ chối nhầm quá nhiều: ở lần 2, 23 trong 31 câu bị từ chối nhầm đã có đúng điều luật trong prompt. Giảm tỉ lệ mẫu từ chối không chữa được. Một nguyên nhân có thể, chưa kiểm chứng: các mẫu "gần đúng nhưng thiếu đáp án" quá giống tình huống thật.

Tôi dừng ở đây vì chỉnh tiếp theo chính bộ câu hỏi dùng để đo sẽ làm điểm đẹp giả. Muốn thử nữa thì cần một bộ câu hỏi riêng để chọn cách làm.

### Dữ liệu huấn luyện

`uv run python -m finetune.build` ghi dữ liệu của lần 2 vào `data/finetune/`. Prompt lấy từ mã đang chạy thật.

| Loại | Số mẫu | Nguồn |
|---|---:|---|
| Hỏi điều luật | 538 | 272 câu soạn từ điều luật, mỗi câu tối đa hai bản: đủ dấu câu và kiểu nhận dạng giọng nói |
| Tính toán | 509 | 15 kiểu quy chế công ty hư cấu, số bốc ngẫu nhiên, đáp án do code tính |
| Vùng lương | 220 | Sinh từ phụ lục Nghị định 399/2026 |
| Phải từ chối | 141 | Câu như trên nhưng đoạn chứa đáp án bị lấy đi, và câu ngoài phạm vi |

- Điều luật dùng trong bộ câu hỏi đánh giá, và các điều nhắc lại cùng nội dung, bị loại khỏi dữ liệu huấn luyện.
- Câu hỏi và câu trả lời do Claude soạn, chưa có người duyệt hết. Test đối chiếu câu trích, con số và phép tính với nguồn.
- Các bước huấn luyện nằm trong [finetune/colab.py](../finetune/colab.py).
