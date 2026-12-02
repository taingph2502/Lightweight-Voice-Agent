# Giấy phép và ghi nguồn

Dự án này phi thương mại. Kho mã không chứa model, dataset hay bản model đã nén; các script tải chúng từ nguồn gốc.

**Mã nguồn của dự án:** chưa chọn giấy phép. Khi chưa có giấy phép, mặc định là giữ mọi quyền.

## Model

| Thành phần | Dùng để | Giấy phép | Lưu ý |
|---|---|---|---|
| [VietNote ASR](https://huggingface.co/Kaisye/VietNote-Zipformer-78M-Streaming) | Nhận dạng giọng nói | CC BY-NC-SA 4.0 | Phi thương mại. Bản tự nén cũng phải theo giấy phép này và ghi nguồn |
| [Zipformer-30M-RNNT-6000h](https://huggingface.co/hynt/Zipformer-30M-RNNT-6000h), bản ONNX của [csukuangfj2](https://huggingface.co/csukuangfj2/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09) | Mốc so sánh; container giọng đọc cũng nạp model này | CC BY-NC-ND 4.0 | Phi thương mại, không phát hành bản đã sửa |
| [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B), [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) | Trả lời | Apache-2.0 | Chạy qua Ollama |
| [bge-m3](https://huggingface.co/BAAI/bge-m3), bản ONNX int8 của [Xenova](https://huggingface.co/Xenova/bge-m3) | Tìm tài liệu | MIT | |
| [Silero VAD](https://github.com/snakers4/silero-vad) | Phát hiện tiếng nói | MIT | |
| [NghiTTS](https://github.com/nghimestudio/nghitts) | Giọng đọc | Kho mã kèm Apache-2.0 | Nguồn không nói rõ quyền sử dụng giọng của từng người. Đừng dùng để giả giọng ai |

Based on VietNote ASR (https://github.com/kaisye/vietnote-asr)

```bibtex
@misc{vietnote_asr_2026,
  author       = {Kaisye},
  title        = {{VietNote ASR}: Streaming {Vietnamese}--{English} Code-Switching Speech Recognition},
  year         = {2026},
  howpublished = {\url{https://github.com/kaisye/vietnote-asr}},
  note         = {Model: VietNote-Zipformer-78M-Streaming, \url{https://huggingface.co/Kaisye/VietNote-Zipformer-78M-Streaming}}
}
```

## Dữ liệu đo

| Bộ dữ liệu | Giấy phép |
|---|---|
| [ViMedCSS](https://huggingface.co/datasets/tensorxt/ViMedCSS) | CC BY 4.0 |
| [FLEURS](https://huggingface.co/datasets/google/fleurs), tiếng Việt | CC BY 4.0 |
| [DEMAND](https://zenodo.org/records/1227121) | CC BY 4.0 |

`spike/results/*.txt` có trích vài câu văn bản của ViMedCSS.

## Phần mềm chính

| Phần mềm | Giấy phép |
|---|---|
| [vnasr](https://github.com/kaisye/vietnote-asr) (chuẩn hóa chữ, đổi số) | Apache-2.0 |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | Apache-2.0 |
| [wyoming-vietnamese](https://github.com/luuquangvu/wyoming-vietnamese) | MIT |

Ý tưởng ban đầu tham khảo từ [axiom-voice-agent](https://github.com/pheonix-delta/axiom-voice-agent); mã ở đây được viết mới.

## Tài liệu mẫu

`tests/tai_lieu_mau/` và `tests/cau_hoi_tai_lieu.json` do AI soạn. Mọi tên, số và giá trong đó đều bịa.

## Quy định lao động

`tai_lieu/lao_dong/` được trích từ văn bản đăng trên [Công báo](https://congbao.chinhphu.vn). Văn bản quy phạm pháp luật không thuộc đối tượng được bảo hộ quyền tác giả (Điều 15 Luật Sở hữu trí tuệ). Nguồn, số hiệu, mã SHA-256 và những phần đã bỏ hoặc hợp nhất nằm trong [nguon.json](tai_lieu/lao_dong/nguon.json).
