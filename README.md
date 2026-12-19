# Lightweight Voice Agent with RAG

**Voice Agent gọn nhẹ, có thể tương tác qua thiết bị có tài nguyên thấp như điện thoại hoặc máy tính (~4GB VRAM), hỗ trợ RAG. ASR (nhận dạng giọng nói), tìm kiếm tài liệu, LLM và TTS đều hoạt động local.**

_Bộ tài liệu đi kèm là quy định lao động Việt Nam, cập nhật đến cuối 12/2026._

![Giao diện: câu hỏi, câu trả lời kèm nguồn và thời gian phản hồi](docs/giao-dien.jpg)

## 1. Tổng quan

**Kết quả chính**, đo trên RTX 3050 Ti 4GB VRAM:

| Câu hỏi                 | Kết quả                                                                          |
| ----------------------- | -------------------------------------------------------------------------------- |
| Phản hồi nhanh tới đâu? | **1,11 giây** (p50), 1,29 giây (p95) từ lúc ngừng nói tới tiếng trả lời đầu tiên |
| Trả lời đúng bao nhiêu? | **80,6%** ở chế độ Nhanh, **92,4%** ở chế độ Chậm                                |
| Có biết từ chối không?  | **80,0%** (Nhanh) và **94,0%** (Chậm) câu ngoài phạm vi được từ chối             |

**Ví dụ sử dụng:**

| Bạn hỏi                                                                          | Trợ lý trả lời                                                                      | Nguồn hiển thị đầu tiên            |
| -------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- | ---------------------------------- |
| Thời gian thử việc tối đa với công việc cần trình độ cao đẳng là bao lâu?        | Thời gian thử việc tối đa với công việc cần trình độ cao đẳng là không quá 60 ngày. | Bộ luật Lao động, Điều 25          |
| Làm thêm giờ vào ngày nghỉ hằng tuần được trả ít nhất bao nhiêu phần trăm lương? | Làm thêm giờ vào ngày nghỉ hằng tuần được trả ít nhất 200% lương.                   | Bộ luật Lao động, Điều 98          |
| Hôm nay giá vàng bao nhiêu?                                                      | Tôi không tìm thấy trong tài liệu.                                                  | Không có, vì câu hỏi ngoài phạm vi |

## 2. Chức năng

| Chức năng                        | Cách hoạt động                                                                                          |
| -------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Hỏi bằng giọng nói hoặc bằng chữ | Dùng trong trình duyệt trên máy tính và điện thoại, hoặc qua dòng lệnh với file WAV                     |
| Trả lời theo tài liệu            | Tìm ba đoạn liên quan nhất rồi yêu cầu model chỉ dùng thông tin trong đó                                |
| Nêu nguồn                        | Hiện tên file và tên điều luật dưới câu trả lời                                                         |
| Từ chối khi thiếu thông tin      | Chặn ở bước tìm kiếm nếu điểm liên quan thấp; nếu lọt qua, model được yêu cầu tự từ chối                |
| Phản hồi sớm                     | Soạn trước câu trả lời khi bạn vừa ngừng nói và đọc từng câu ngay khi câu đó viết xong                  |
| Nhớ ngữ cảnh                     | Giữ sáu lượt hỏi đáp gần nhất, hiểu các câu nối tiếp ngắn như "còn ngày lễ thì sao"                     |
| Hai chế độ trả lời               | **Nhanh** (model 1,7B) và **Chậm** (model 4B), đổi ngay trên giao diện                                  |
| Theo dõi tình trạng              | `/health` báo phần nào chưa sẵn sàng; thời gian từng khâu được ghi lại, không kèm nội dung hay âm thanh |

## 3. Giới hạn

**Độ chính xác:**

- Câu cần tính toán hoặc kết hợp nhiều quy định thường dễ bị suy luận sai.
- Từ tiếng Anh hay bị nghe sai, nhất là tên kỹ thuật. Khi dùng thử, "wifi" từng thành "ngoài phi", "docker" từng thành "dgcl".

**Tương tác:**

- Nghỉ giữa câu từ khoảng 0,7 giây trở lên thì câu bị coi là đã hết.
- Mỗi kết nối là một cuộc trò chuyện riêng. Mất kết nối là mất ngữ cảnh.

## 4. Cài đặt và sử dụng

### 4.1 Cài đặt

```powershell
uv sync
uv run python scripts/download_models.py vad vietnote-int8 bge-m3
ollama pull qwen3:1.7b
ollama pull hf.co/unsloth/Qwen3.5-4B-GGUF:Q4_K_M
```

### 4.2 Sử dụng

```powershell
docker compose up -d --build
```

1. Mở <http://localhost:8000> và chờ dòng "Các dịch vụ đã sẵn sàng".
2. Bấm **Bật mic** rồi nói, hoặc gõ câu hỏi và bấm **Gửi**.
3. Nghe câu trả lời và đối chiếu với nguồn hiện bên dưới.

Dừng bằng `docker compose down`.

## 5. Kiến trúc

GPU chỉ dành cho mô hình ngôn ngữ; mọi khâu khác chạy trên CPU để vừa trong 4 GB VRAM. Nét liền là dữ liệu của một lượt hỏi, nét đứt là file được đọc hoặc ghi.

```mermaid
flowchart TB
    browser["<b>Trình duyệt</b> trên máy tính hoặc điện thoại<br/>mic, giao diện, loa"]

    subgraph agent["Container agent"]
        ws["<b>Máy chủ FastAPI</b><br/>WebSocket /ws, trang web, /health"]
        session["<b>Phiên trò chuyện</b><br/>trạng thái, lịch sử, bản nháp, hủy lượt"]
        vad["<b>Silero VAD</b><br/>phát hiện hết câu"]
        asr["<b>VietNote ASR int8</b><br/>tiếng nói thành chữ"]
        rag["<b>bge-m3 int8</b><br/>tìm 3 đoạn, soạn prompt"]
        split["<b>Tách câu</b><br/>bỏ markdown, đưa từng câu đi đọc"]
    end

    ollama["<b>Ollama</b> trên Windows<br/>Qwen3-1.7B hoặc Qwen3.5-4B"]
    tts["<b>Container tts</b><br/>NghiTTS, giao thức Wyoming"]

    docs[("tai_lieu/<br/>và chỉ mục vector")]
    logs[("logs/timing.jsonl<br/>chỉ có thời gian")]

    browser <-->|"âm thanh, chữ, nguồn"| ws
    ws <--> session
    session -->|"① âm thanh"| vad
    vad -->|"② trọn một câu"| asr
    asr -->|"③ câu hỏi"| rag
    rag -->|"④ prompt"| ollama
    ollama -->|"⑤ luồng chữ"| split
    split -->|"⑥ từng câu"| tts
    tts -->|"⑦ âm thanh trả lời"| session

    docs -.-> rag
    session -.-> logs

    classDef cpu fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef gpu fill:#ffedd5,stroke:#ea580c,color:#431407
    classDef client fill:#dcfce7,stroke:#16a34a,color:#052e16
    classDef store fill:#f3f4f6,stroke:#6b7280,color:#111827
    class ws,session,vad,asr,rag,split,tts cpu
    class ollama gpu
    class browser client
    class docs,logs store
```

🟩 Trình duyệt · 🟦 CPU · 🟧 GPU · ⬜ File trên đĩa

| Thành phần                                | Mã nguồn                                                                                         |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Máy chủ web, kiểm tra nguồn gọi WebSocket | [agent/server.py](agent/server.py)                                                               |
| Trạng thái phiên, lịch sử, hủy lượt       | [agent/session.py](agent/session.py)                                                             |
| Bản nháp, prompt, ghép LLM với giọng đọc  | [agent/pipeline.py](agent/pipeline.py)                                                           |
| Phát hiện hết câu, nhận dạng giọng nói    | [agent/vad.py](agent/vad.py), [agent/asr.py](agent/asr.py)                                       |
| Cắt đoạn, lập chỉ mục, tìm kiếm           | [agent/rag.py](agent/rag.py)                                                                     |
| Gọi Ollama, giọng đọc, tách câu           | [agent/llm.py](agent/llm.py), [agent/tts.py](agent/tts.py), [agent/text_vi.py](agent/text_vi.py) |

## 6. Pipeline xử lý

### 6.1 Một lượt hỏi bằng giọng nói

Trợ lý bắt đầu soạn câu trả lời sau 0,3 giây im lặng, nhưng đủ 0,7 giây mới gửi ra. Nếu bạn nói tiếp, bản nháp bị bỏ và không ai thấy nó.

```mermaid
sequenceDiagram
    autonumber
    actor U as Người dùng
    participant S as Phiên trò chuyện
    participant A as ASR (CPU)
    participant R as Tìm tài liệu (CPU)
    participant L as LLM (GPU)
    participant T as Giọng đọc (CPU)

    U->>S: Âm thanh, mỗi khung 32 ms
    Note over S: Im lặng 0,3 giây: soạn bản nháp
    S->>A: Âm thanh của câu
    A->>R: Câu hỏi dạng chữ
    alt Điểm cao nhất từ 0,5 trở lên
        R->>L: Prompt kèm 3 đoạn tài liệu
        L-->>S: Luồng chữ, giữ trong bản nháp
    else Dưới 0,5
        R-->>S: "Tôi không tìm thấy trong tài liệu."
    end
    alt Người dùng nói tiếp
        S--xL: Hủy bản nháp, quay lại nghe
    else Im lặng đủ 0,7 giây
        S-->>U: Câu hỏi đã nghe và chữ trả lời
        loop Mỗi câu vừa viết xong
            S->>T: Một câu
            T-->>S: Âm thanh của câu
            S-->>U: Phát âm thanh
        end
        S-->>U: Nguồn và thời gian phản hồi
        U->>S: Đã phát xong, mở mic trở lại
    end
```

### 6.2 Trạng thái của phiên

```mermaid
stateDiagram-v2
    direction LR
    idle: Sẵn sàng
    listening: Đang nghe
    thinking: Đang nghĩ
    speaking: Đang nói

    [*] --> idle
    idle --> listening: bật mic
    listening --> idle: tắt mic
    idle --> thinking: gửi chữ
    listening --> thinking: hết câu
    thinking --> speaking: có âm thanh đầu tiên
    thinking --> listening: Dừng hoặc lỗi
    speaking --> listening: phát xong hoặc Dừng
```

Nếu mic đang tắt, lượt hỏi kết thúc ở "Sẵn sàng" thay vì "Đang nghe". Mỗi lượt có số riêng, nên trình duyệt bỏ được âm thanh đến muộn của lượt đã dừng. Lượt bị dừng không được đưa vào lịch sử.

### 6.3 Từ tài liệu tới câu trả lời

Khi khởi động, tài liệu được cắt đoạn và lập chỉ mục. Chỉ mục được lưu lại, nên file không đổi thì không phải tính lại.

```mermaid
flowchart LR
    d["File .md, .txt"] --> h["Cắt theo tiêu đề,<br/>với luật là từng điều"]
    h --> c["Mục trên 200 từ:<br/>cắt theo khoản, điểm, câu;<br/>lặp lại câu dẫn"]
    c --> e["Tạo vector<br/>bằng bge-m3"]
    e --> m[("Chỉ mục<br/>1.046 đoạn")]

    classDef cpu fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef store fill:#f3f4f6,stroke:#6b7280,color:#111827
    class d,h,c,e cpu
    class m store
```

Với mỗi câu hỏi, trợ lý có hai lớp từ chối: ngưỡng điểm ở bước tìm kiếm, rồi tới mô hình ngôn ngữ.

```mermaid
flowchart TB
    q["Câu hỏi"] --> f{"Câu nối tiếp ngắn?"}
    f -->|có| j["Ghép với câu hỏi trước"]
    f -->|không| s["So với mọi đoạn trong chỉ mục,<br/>lấy 3 đoạn điểm cao nhất"]
    j --> s
    s --> t{"Điểm cao nhất<br/>từ 0,5 trở lên?"}
    t -->|có| l["LLM trả lời<br/>dựa trên 3 đoạn"]
    t -->|không| n["Tôi không tìm thấy<br/>trong tài liệu"]
    l -->|đủ thông tin| o["Câu trả lời kèm nguồn có điểm<br/>sát đoạn tốt nhất"]
    l -->|thiếu thông tin| n

    classDef cpu fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef gpu fill:#ffedd5,stroke:#ea580c,color:#431407
    class q,f,j,s,t,n,o cpu
    class l gpu
```

## 7. Cấu hình và model

### 7.1 Model đang dùng

| Khâu                                 | Model                                  | Chạy trên                   |           Dung lượng |
| ------------------------------------ | -------------------------------------- | --------------------------- | -------------------: |
| Phát hiện tiếng nói                  | Silero VAD                             | CPU                         |            dưới 1 MB |
| Nhận dạng giọng nói                  | VietNote ASR, bản offline, int8        | CPU, 4 luồng                |                88 MB |
| Tìm tài liệu                         | bge-m3, ONNX int8                      | CPU                         |        khoảng 560 MB |
| Trả lời, chế độ **Nhanh** (mặc định) | `qwen3:1.7b`                           | GPU, nằm trọn               |               1,4 GB |
| Trả lời, chế độ **Chậm**             | `hf.co/unsloth/Qwen3.5-4B-GGUF:Q4_K_M` | GPU khoảng 50%, còn lại CPU |               3,4 GB |
| Giọng đọc                            | NghiTTS, giọng `ngoc-huyen-moi`        | CPU, container riêng        | tải khi chạy lần đầu |

### 7.2 Thiết lập mặc định

Mọi thiết lập nằm trong [config.toml](config.toml). Sau khi sửa, chạy `docker compose restart agent`.

| Mục        | Thiết lập                   |            Mặc định | Ý nghĩa                                                                   |
| ---------- | --------------------------- | ------------------: | ------------------------------------------------------------------------- |
| `[vad]`    | `min_silence`               |            0,7 giây | Im lặng chừng này là hết câu. Giảm thì nhanh hơn nhưng dễ cắt ngang       |
|            | `early_silence`             |            0,3 giây | Im lặng chừng này thì soạn trước. `0` là tắt                              |
|            | `threshold`                 |                 0,5 | Ngưỡng nhận là có tiếng nói                                               |
|            | `min_speech` / `max_speech` |      0,25 / 20 giây | Độ dài tiếng nói ngắn nhất và dài nhất của một đoạn                       |
| `[asr]`    | `num_threads`               |                   4 | Số luồng CPU                                                              |
| `[llm]`    | `num_ctx` / `num_predict`   |          4096 / 200 | Token tối đa của ngữ cảnh / câu trả lời                                   |
|            | `temperature`               |                   0 | Giảm ngẫu nhiên, để câu trả lời ổn định hơn                               |
|            | `keep_alive`                |             30 phút | Thời gian giữ model trong bộ nhớ sau lần dùng cuối                        |
|            | `default_mode`              |              `fast` | Model được nạp sẵn khi khởi động                                          |
| `[rag]`    | `folder`                    | `tai_lieu/lao_dong` | Thư mục tài liệu                                                          |
|            | `top_k`                     |                   3 | Số đoạn đưa vào prompt                                                    |
|            | `min_score`                 |                 0,5 | Điểm thấp hơn thì từ chối ngay, không gọi LLM                             |
| `[server]` | `history_turns`             |                   6 | Số lượt hỏi đáp được nhớ                                                  |
| `[tts]`    | `voice`                     |                rỗng | Rỗng là giọng đầu tiên trong `TTS_VOICE` của [compose.yaml](compose.yaml) |

Chế độ suy nghĩ của Qwen luôn được tắt trong mã để giảm độ trễ.

### 7.3 Đổi model hoặc giọng đọc

- **Đổi LLM:** tải model bằng `ollama pull`, rồi sửa tên ở `fast` hoặc `quality` trong `[llm.modes]`. Giữ nguyên hai khóa này vì giao diện và công cụ đo dùng chúng.
- **Đổi giọng:** đặt `voice` thành `thanh-phuong-viettel`, hoặc thêm giọng khác vào `TTS_VOICE`.
- **Đổi model embedding:** phải sửa mã và chọn lại `min_score`, vì thang điểm của mỗi model khác nhau.

Giao diện web luôn mở ở chế độ Nhanh, kể cả khi `default_mode` là `quality`.

### 7.4 Biến môi trường

| Biến                                               | Dùng khi                   | Tác dụng                                                     |
| -------------------------------------------------- | -------------------------- | ------------------------------------------------------------ |
| `AGENT_PORT`                                       | Docker, trong `.env`       | Cổng trên máy, mặc định 8000                                 |
| `ALLOWED_HOSTS`                                    | Docker hoặc chạy trực tiếp | Thêm tên máy được phép mở WebSocket, cách nhau bằng dấu phẩy |
| `OLLAMA_URL`, `TTS_HOST`, `TTS_PORT`, `RAG_FOLDER` | Chạy trực tiếp             | Ghi đè giá trị tương ứng trong `config.toml`                 |

## 8. Kết quả đánh giá

### 8.1 Cách đo

```mermaid
flowchart LR
    subgraph input["Dữ liệu"]
        direction TB
        a["Giọng nói<br/>ViMedCSS 2.267 câu<br/>FLEURS 857 câu"]
        b["Tiếng ồn DEMAND<br/>3 môi trường × 3 mức"]
        c["300 câu hỏi lao động<br/>170 một bước, 80 nhiều bước,<br/>50 ngoài phạm vi"]
        d["20 câu hỏi do TTS đọc<br/>× 2 vòng"]
    end
    subgraph measure["Phép đo"]
        direction TB
        m1["Nhận dạng, lượng tử hóa"]
        m2["Độ bền với tiếng ồn"]
        m3["Ngưỡng im lặng"]
        m4["Tìm kiếm và trả lời"]
        m5["Độ trễ qua WebSocket thật"]
    end
    a --> m1
    a --> m2
    b --> m2
    a --> m3
    c --> m4
    d --> m5
    m1 & m2 & m3 & m4 & m5 --> json[("Số liệu JSON<br/>lưu trong repo")]
    json --> report["report.py sinh<br/>báo cáo, biểu đồ, bảng README"]
    report --> ci{"CI sinh lại:<br/>có khớp không?"}
    ci -->|khớp| ok["Đạt"]
    ci -->|lệch| fail["CI báo lỗi"]

    classDef data fill:#dcfce7,stroke:#16a34a,color:#052e16
    classDef work fill:#dbeafe,stroke:#2563eb,color:#172554
    classDef store fill:#f3f4f6,stroke:#6b7280,color:#111827
    class a,b,c,d data
    class m1,m2,m3,m4,m5,report,ci,ok,fail work
    class json store
```

- Các tỷ lệ có khoảng tin cậy 95%, tính bằng bootstrap 2.000 lần theo câu và ghi trong ngoặc.
- Khi so hai model nhận dạng, mức chênh được tính trên cùng các câu.
- Dữ liệu tải về được ghim phiên bản. Bộ câu hỏi nằm trong repo.

### 8.2 Số liệu

Các bảng trong phần này do [eval/report.py](eval/report.py) ghi từ số liệu JSON. WER là tỷ lệ lỗi từ, càng thấp càng tốt.

<!-- prettier-ignore-start -->
<!-- ket-qua: eval/report.py ghi -->

| Nhận dạng                               | VietNote int8 (đang dùng) | Zipformer-vi int8 |
| --------------------------------------- | ------------------------: | ----------------: |
| WER, ViMedCSS test                      |         12,5% (11,9–13,1) | 18,1% (17,4–18,8) |
| WER, ViMedCSS hard                      |         18,9% (17,7–20,2) | 22,9% (21,5–24,4) |
| WER, FLEURS vi                          |            6,7% (6,1–7,4) |    6,6% (6,0–7,1) |
| Đúng thuật ngữ tiếng Anh, ViMedCSS test |         71,1% (68,8–73,4) | 25,3% (23,2–27,4) |
| Đúng thuật ngữ tiếng Anh, ViMedCSS hard |         25,1% (21,9–28,1) | 18,7% (16,0–21,6) |

| Từ lúc ngừng nói tới tiếng đầu tiên |       p50 |       p95 |
| ----------------------------------- | --------: | --------: |
| Nhanh                               | 1,11 giây | 1,29 giây |
| Chậm                                | 2,75 giây | 3,59 giây |

| Trả lời theo quy định lao động |              Đúng | Từ chối đúng câu ngoài phạm vi | Đúng câu nhiều bước |
| ------------------------------ | ----------------: | -----------------------------: | ------------------: |
| Nhanh                          | 80,6% (74,7–86,5) |              80,0% (68,0–90,0) |    15,0% (7,5–22,5) |
| Chậm                           | 92,4% (88,2–95,9) |             94,0% (86,0–100,0) |   41,2% (30,0–52,5) |

- Tiếng ồn quán ăn ở SNR 5 dB làm WER đổi +7,1 (+5,7 đến +8,4) điểm %.
- Ngưỡng im lặng 0,7 giây cắt ngang 3,0% (1,3–5,0) câu ngắn.
  <!-- het-ket-qua -->
  <!-- prettier-ignore-end -->

![Độ trễ trung bình theo từng khâu của hai chế độ](eval/results/latency.png)

Ở chế độ Nhanh, khoản lớn nhất là chờ để chắc rằng bạn đã nói xong, không phải mô hình ngôn ngữ. Ngưỡng 0,7 giây được chọn từ đường cong dưới đây: đó là ngưỡng nhỏ nhất trong các mức đã thử cắt ngang không quá 5% câu ngắn.

![Tỷ lệ câu bị cắt ngang theo ngưỡng im lặng](eval/results/endpoint.png)

Kết quả về lượng tử hóa, từng mức tiếng ồn và tìm tài liệu nằm trong [báo cáo đầy đủ](eval/results/BAO_CAO.md).

## 9. Quyết định dựa trên số đo

| Vấn đề                                                     | Đã làm                                      | Kết quả đo được                                                                         |
| ---------------------------------------------------------- | ------------------------------------------- | --------------------------------------------------------------------------------------- |
| Nhận dạng thuật ngữ tiếng Anh trong câu tiếng Việt còn kém | So VietNote với Zipformer-vi, chọn VietNote | Đúng thuật ngữ trên ViMedCSS hard: 18,7% → **25,1%**; WER giảm 4,0 điểm %               |
| Cần dành GPU cho LLM                                       | Chạy nhận dạng bằng bản int8 trên CPU       | 279 MB → **88 MB**, nhanh khoảng 40 lần thời gian thực; đổi lại WER tăng 0,6–1,0 điểm % |
| Nén model có thể làm hỏng chất lượng                       | So nén per-tensor với per-channel           | Per-tensor đẩy WER lên 76–82%; per-channel cho WER bằng bản int8 của tác giả            |
| Chờ hết câu làm phản hồi chậm                              | Soạn trước từ 0,3 giây im lặng              | Biết câu hỏi sớm hơn khoảng **0,38 giây**, WER không kém đi                             |
| Tìm sai điều luật                                          | Đổi embedding từ e5-small sang bge-m3       | Điều đúng có trong 3 đoạn đầu: 85,5% → **91,8%**                                        |

## 10. Dùng trên điện thoại

Trình duyệt chỉ cho dùng mic trên HTTPS, nên điện thoại kết nối qua [Tailscale](https://tailscale.com).

<details>
<summary><b>Các bước thiết lập</b></summary>

1. Cài Tailscale trên máy tính và điện thoại, đăng nhập cùng một tài khoản.
2. Trong trang quản trị Tailscale, mục DNS, bật MagicDNS và HTTPS Certificates.
3. Trên máy tính, chạy lệnh dưới. Lệnh in ra địa chỉ dạng `https://ten-may.ten-mang.ts.net`.

   ```powershell
   tailscale serve --bg 8000
   ```

   Nếu báo không tìm thấy lệnh `tailscale`, hãy mở cửa sổ PowerShell mới.

4. Ghi tên máy đó, không có `https://`, vào file `.env` cạnh `compose.yaml`, rồi chạy lại `docker compose up -d`:

   ```dotenv
   ALLOWED_HOSTS=ten-may.ten-mang.ts.net
   ```

5. Mở địa chỉ `https://…` trên điện thoại. Tắt chia sẻ bằng `tailscale serve reset`.

**Lỗi `DNS_PROBE_FINISHED_NXDOMAIN`** thường là do Tailscale trên điện thoại đã tắt. Hãy khóa ứng dụng ở màn hình đó, bật Tự khởi động và để pin ở mức Không hạn chế.

**Về riêng tư:** bật HTTPS Certificates sẽ đưa tên máy và tên mạng tailnet vào nhật ký chứng chỉ công khai. Nội dung trò chuyện vẫn chỉ đi trong mạng Tailscale của bạn.

</details>
