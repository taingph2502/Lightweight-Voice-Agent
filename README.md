# Trợ lý giọng nói tiếng Việt chạy trên laptop 4 GB VRAM

[![CI](https://github.com/taingph2502/low-resource-voice-agent-cu/actions/workflows/ci.yml/badge.svg)](https://github.com/taingph2502/low-resource-voice-agent-cu/actions/workflows/ci.yml)
[![Mã nguồn: MIT](https://img.shields.io/badge/m%C3%A3%20ngu%E1%BB%93n-MIT-blue)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue)](.python-version)

Bạn hỏi bằng giọng nói, trợ lý tìm câu trả lời trong bộ tài liệu của bạn, đọc to câu trả lời và chỉ ra nguồn. Nhận dạng giọng nói, tìm kiếm, mô hình ngôn ngữ và giọng đọc đều chạy trên máy của bạn; âm thanh và câu hỏi không được gửi lên dịch vụ đám mây nào.

Bộ tài liệu đi kèm là quy định lao động Việt Nam. Bạn có thể thay bằng file `.md` hoặc `.txt` của mình.

![Giao diện: câu hỏi, câu trả lời kèm nguồn và thời gian phản hồi](docs/giao-dien.jpg)

**Kết quả chính**, đo trên laptop RTX 3050 Ti 4 GB và Ryzen 7 5800H:

| Câu hỏi | Kết quả | Điều kiện đo |
| --- | --- | --- |
| Phản hồi nhanh tới đâu? | **1,11 giây** (p50), 1,29 giây (p95) từ lúc ngừng nói tới tiếng trả lời đầu tiên | Chế độ Nhanh, 40 lượt, tài liệu mẫu ngắn |
| Trả lời đúng bao nhiêu? | **80,6%** ở chế độ Nhanh, **92,4%** ở chế độ Kỹ hơn | 170 câu một bước về quy định lao động, nhập bằng chữ |
| Có biết từ chối không? | **80,0%** và **94,0%** câu ngoài phạm vi được từ chối | 50 câu ngoài phạm vi |
| Còn yếu ở đâu? | Chỉ đúng **15,0%** và **41,2%** câu phải suy luận nhiều bước | 80 câu cần áp quy định vào số liệu |

> [!IMPORTANT]
> Đây là dự án portfolio, phi thương mại, và **không phải công cụ tư vấn pháp lý**. Câu trả lời có thể sai; hãy mở nguồn được dẫn để kiểm tra.

**Mục lục:** [Ví dụ](#ví-dụ-sử-dụng) · [Chức năng](#chức-năng) · [Giới hạn](#giới-hạn) · [Bắt đầu nhanh](#bắt-đầu-nhanh) · [Kiến trúc](#kiến-trúc-hệ-thống) · [Pipeline](#pipeline-xử-lý) · [Cấu hình](#cấu-hình-và-model) · [Kết quả](#kết-quả-đánh-giá) · [Giá trị](#dự-án-đã-làm-được-gì) · [Đã thử và bỏ](#đã-thử-và-bỏ) · [Tài liệu](#tài-liệu-tra-cứu) · [Điện thoại](#dùng-trên-điện-thoại) · [Phát triển](#phát-triển) · [Giấy phép](#giấy-phép)

## Ví dụ sử dụng

Các câu trả lời dưới đây được chép nguyên văn từ hệ thống đang chạy ngày 28/12/2026: chế độ Nhanh, câu hỏi gõ bằng chữ.

| Bạn hỏi | Trợ lý trả lời | Nguồn hiển thị đầu tiên |
| --- | --- | --- |
| Thời gian thử việc tối đa với công việc cần trình độ cao đẳng là bao lâu? | Thời gian thử việc tối đa với công việc cần trình độ cao đẳng là không quá 60 ngày. | Bộ luật Lao động, Điều 25 |
| Làm thêm giờ vào ngày nghỉ hằng tuần được trả ít nhất bao nhiêu phần trăm lương? | Làm thêm giờ vào ngày nghỉ hằng tuần được trả ít nhất 200% lương. | Bộ luật Lao động, Điều 98 |
| Hôm nay giá vàng bao nhiêu? | Tôi không tìm thấy trong tài liệu. | Không có, vì câu hỏi ngoài phạm vi |
| Thủ tục ly hôn cần giấy tờ gì? | ❌ *Thủ tục ly hôn cần các giấy tờ như bản sao giấy khai sinh…* | Luật Bảo hiểm xã hội, Điều 61 |

Câu cuối là một **lỗi thật**: tài liệu không nói về ly hôn, nhưng trợ lý lấy nhầm hồ sơ thai sản để trả lời. Nguồn hiển thị giúp bạn phát hiện lỗi kiểu này.

Hai chế độ khác nhau rõ nhất ở câu cần tính toán. Với câu "Lương giờ của tôi là 50 nghìn, làm thêm bốn tiếng ngày chủ nhật thì được bao nhiêu tiền?" trong bộ đánh giá, chế độ Nhanh áp nhầm mức 150% và trả lời 300 nghìn, còn chế độ Kỹ hơn trả lời đúng 400 nghìn (50 × 200% × 4).

## Chức năng

| Chức năng | Cách hoạt động |
| --- | --- |
| Hỏi bằng giọng nói hoặc bằng chữ | Dùng trong trình duyệt trên máy tính và điện thoại, hoặc qua dòng lệnh với file WAV |
| Trả lời theo tài liệu | Tìm ba đoạn liên quan nhất rồi yêu cầu model chỉ dùng thông tin trong đó |
| Nêu nguồn | Hiện tên file và tên điều luật dưới câu trả lời |
| Từ chối khi thiếu thông tin | Chặn ở bước tìm kiếm nếu điểm liên quan thấp; nếu lọt qua, model được yêu cầu tự từ chối |
| Phản hồi sớm | Soạn trước câu trả lời khi bạn vừa ngừng nói và đọc từng câu ngay khi câu đó viết xong |
| Dừng giữa chừng | Nút **Dừng** hủy cả phần soạn chữ lẫn giọng đọc |
| Nhớ ngữ cảnh | Giữ sáu lượt hỏi đáp gần nhất, hiểu các câu nối tiếp ngắn như "còn ngày lễ thì sao" |
| Hai chế độ trả lời | **Nhanh** (model 1,7B) và **Kỹ hơn** (model 4B), đổi ngay trên giao diện |
| Theo dõi tình trạng | `/health` báo phần nào chưa sẵn sàng; thời gian từng khâu được ghi lại, không kèm nội dung hay âm thanh |

## Giới hạn

**Độ chính xác**

- Câu cần tính toán hoặc kết hợp nhiều quy định sai nhiều hơn đúng, ở cả hai chế độ.
- Một phần câu ngoài phạm vi vẫn được trả lời thay vì từ chối: 20% ở chế độ Nhanh, 6% ở chế độ Kỹ hơn.
- Từ tiếng Anh hay bị nghe sai, nhất là tên kỹ thuật. Khi dùng thử, "wifi" từng thành "ngoài phi", "docker" từng thành "dgcl".

**Tương tác**

- Không ngắt lời được bằng giọng nói: trợ lý không nghe trong lúc đang nghĩ hoặc nói. Hãy bấm **Dừng**.
- Nghỉ giữa câu từ khoảng 0,7 giây trở lên thì câu bị coi là đã hết.
- Mỗi kết nối là một cuộc trò chuyện riêng. Mất kết nối là mất ngữ cảnh.

**Tài nguyên**

- Model 4B chỉ nằm khoảng 50% trên GPU 4 GB, nên chế độ Kỹ hơn chậm hơn khoảng 2,5 lần.
- Máy đang chạy việc nặng thì trợ lý có thể khựng vài giây. Câu đầu tiên sau khi model được nạp lại cũng chậm hơn.
- Lần chạy đầu với bộ quy định lao động phải lập chỉ mục vài phút. Trong lúc đó trợ lý chưa trả lời được; các lần sau dùng lại chỉ mục.

**Phạm vi đánh giá**

- Chưa đo với người dùng thật. Xem [cách đọc các con số](#cách-đọc-các-con-số-này).

## Bắt đầu nhanh

### Yêu cầu

- Windows với [uv](https://docs.astral.sh/uv/), [Docker Desktop](https://www.docker.com/products/docker-desktop/) và [Ollama](https://ollama.com). Dự án mới chỉ được chạy đầy đủ trên Windows 11.
- GPU NVIDIA 4 GB VRAM là cấu hình đã đo.
- Khoảng 4 GB ổ đĩa cho model và image của chế độ Nhanh, thêm 3,4 GB cho chế độ Kỹ hơn. Chưa tính thư viện Python và model giọng đọc.

### Cài đặt

```powershell
git clone https://github.com/taingph2502/low-resource-voice-agent-cu.git
```

```powershell
cd low-resource-voice-agent-cu
```

```powershell
uv sync
```

```powershell
uv run python scripts/download_models.py vad vietnote-int8 bge-m3
```

```powershell
ollama pull qwen3:1.7b
```

Chỉ cần thêm model này nếu muốn dùng chế độ Kỹ hơn:

```powershell
ollama pull hf.co/unsloth/Qwen3.5-4B-GGUF:Q4_K_M
```

### Chạy

```powershell
docker compose up -d --build
```

1. Mở <http://localhost:8000> và chờ dòng "Các dịch vụ đã sẵn sàng".
2. Bấm **Bật mic** rồi nói, hoặc gõ câu hỏi và bấm **Gửi**.
3. Nghe câu trả lời và đối chiếu với nguồn hiện bên dưới.

Dừng bằng `docker compose down`.

### Khi gặp lỗi

| Hiện tượng | Cách xử lý |
| --- | --- |
| Trang báo một phần chưa sẵn sàng | Mở <http://localhost:8000/health> để xem phần nào lỗi và lệnh cần chạy |
| Không gọi được Ollama | Kiểm tra Ollama đang chạy và `ollama list` có `qwen3:1.7b` |
| Cổng 8000 đang bận | Đặt `AGENT_PORT=8001` trong file `.env`, rồi chạy lại `docker compose up -d` |
| Trình duyệt không cho dùng mic | Dùng `localhost` hoặc HTTPS; mở bằng địa chỉ IP trong mạng nội bộ sẽ bị chặn |
| Báo model không nằm trọn trên GPU | Đóng bớt ứng dụng đang dùng GPU. Ở chế độ Kỹ hơn, việc này là bình thường trên GPU 4 GB |

## Kiến trúc hệ thống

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

| Thành phần | Mã nguồn |
| --- | --- |
| Máy chủ web, kiểm tra nguồn gọi WebSocket | [agent/server.py](agent/server.py) |
| Trạng thái phiên, lịch sử, hủy lượt | [agent/session.py](agent/session.py) |
| Bản nháp, prompt, ghép LLM với giọng đọc | [agent/pipeline.py](agent/pipeline.py) |
| Phát hiện hết câu, nhận dạng giọng nói | [agent/vad.py](agent/vad.py), [agent/asr.py](agent/asr.py) |
| Cắt đoạn, lập chỉ mục, tìm kiếm | [agent/rag.py](agent/rag.py) |
| Gọi Ollama, giọng đọc, tách câu | [agent/llm.py](agent/llm.py), [agent/tts.py](agent/tts.py), [agent/text_vi.py](agent/text_vi.py) |

## Pipeline xử lý

### Một lượt hỏi bằng giọng nói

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

### Trạng thái của phiên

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

### Từ tài liệu tới câu trả lời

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

## Cấu hình và model

### Model đang dùng

| Khâu | Model | Chạy trên | Dung lượng |
| --- | --- | --- | ---: |
| Phát hiện tiếng nói | Silero VAD | CPU | dưới 1 MB |
| Nhận dạng giọng nói | VietNote ASR, bản offline, int8 | CPU, 4 luồng | 88 MB |
| Tìm tài liệu | bge-m3, ONNX int8 | CPU | khoảng 560 MB |
| Trả lời, chế độ **Nhanh** (mặc định) | `qwen3:1.7b` | GPU, nằm trọn | 1,4 GB |
| Trả lời, chế độ **Kỹ hơn** | `hf.co/unsloth/Qwen3.5-4B-GGUF:Q4_K_M` | GPU khoảng 50%, còn lại CPU | 3,4 GB |
| Giọng đọc | NghiTTS, giọng `ngoc-huyen-moi` | CPU, container riêng | tải khi chạy lần đầu |

Model tải bằng script được ghim phiên bản và kiểm tra SHA-256. Image giọng đọc được ghim theo digest.

### Thiết lập mặc định

Mọi thiết lập nằm trong [config.toml](config.toml). Sau khi sửa, chạy `docker compose restart agent`.

| Mục | Thiết lập | Mặc định | Ý nghĩa |
| --- | --- | ---: | --- |
| `[vad]` | `min_silence` | 0,7 giây | Im lặng chừng này là hết câu. Giảm thì nhanh hơn nhưng dễ cắt ngang |
| | `early_silence` | 0,3 giây | Im lặng chừng này thì soạn trước. `0` là tắt |
| | `threshold` | 0,5 | Ngưỡng nhận là có tiếng nói |
| | `min_speech` / `max_speech` | 0,25 / 20 giây | Độ dài tiếng nói ngắn nhất và dài nhất của một đoạn |
| `[asr]` | `num_threads` | 4 | Số luồng CPU |
| `[llm]` | `num_ctx` / `num_predict` | 4096 / 200 | Token tối đa của ngữ cảnh / câu trả lời |
| | `temperature` | 0 | Giảm ngẫu nhiên, để câu trả lời ổn định hơn |
| | `keep_alive` | 30 phút | Thời gian giữ model trong bộ nhớ sau lần dùng cuối |
| | `default_mode` | `fast` | Model được nạp sẵn khi khởi động |
| `[rag]` | `folder` | `tai_lieu/lao_dong` | Thư mục tài liệu |
| | `top_k` | 3 | Số đoạn đưa vào prompt |
| | `min_score` | 0,5 | Điểm thấp hơn thì từ chối ngay, không gọi LLM |
| `[server]` | `history_turns` | 6 | Số lượt hỏi đáp được nhớ |
| `[tts]` | `voice` | rỗng | Rỗng là giọng đầu tiên trong `TTS_VOICE` của [compose.yaml](compose.yaml) |

Chế độ suy nghĩ của Qwen luôn được tắt trong mã để giảm độ trễ.

### Đổi model hoặc giọng đọc

- **Đổi LLM:** tải model bằng `ollama pull`, rồi sửa tên ở `fast` hoặc `quality` trong `[llm.modes]`. Giữ nguyên hai khóa này vì giao diện và công cụ đo dùng chúng.
- **Đổi giọng:** đặt `voice` thành `thanh-phuong-viettel`, hoặc thêm giọng khác vào `TTS_VOICE`.
- **Đổi model embedding:** phải sửa mã và chọn lại `min_score`, vì thang điểm của mỗi model khác nhau.

Giao diện web luôn mở ở chế độ Nhanh, kể cả khi `default_mode` là `quality`.

### Biến môi trường

| Biến | Dùng khi | Tác dụng |
| --- | --- | --- |
| `AGENT_PORT` | Docker, trong `.env` | Cổng trên máy, mặc định 8000 |
| `ALLOWED_HOSTS` | Docker hoặc chạy trực tiếp | Thêm tên máy được phép mở WebSocket, cách nhau bằng dấu phẩy |
| `OLLAMA_URL`, `TTS_HOST`, `TTS_PORT`, `RAG_FOLDER` | Chạy trực tiếp | Ghi đè giá trị tương ứng trong `config.toml` |

## Kết quả đánh giá

### Cách đo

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

### Số liệu

Các bảng trong phần này do [eval/report.py](eval/report.py) ghi từ số liệu JSON. WER là tỷ lệ lỗi từ, càng thấp càng tốt.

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

![Độ trễ trung bình theo từng khâu của hai chế độ](eval/results/latency.png)

Ở chế độ Nhanh, khoản lớn nhất là chờ để chắc rằng bạn đã nói xong, không phải mô hình ngôn ngữ. Ngưỡng 0,7 giây được chọn từ đường cong dưới đây: đó là ngưỡng nhỏ nhất trong các mức đã thử cắt ngang không quá 5% câu ngắn.

![Tỷ lệ câu bị cắt ngang theo ngưỡng im lặng](eval/results/endpoint.png)

Kết quả về lượng tử hóa, từng mức tiếng ồn và tìm tài liệu nằm trong [báo cáo đầy đủ](eval/results/BAO_CAO.md).

### Cách đọc các con số này

- **Chưa có người dùng thật.** Dữ liệu nhận dạng chủ yếu là lời giảng y tế và câu đọc.
- **Độ trễ và độ chính xác được đo trên hai bộ tài liệu khác nhau.** Độ trễ dùng 15 tài liệu mẫu ngắn. Quy định lao động có đoạn dài hơn, nên thời gian thực tế có thể khác. Số đo cũng không gồm mic, loa, trình duyệt và mạng ngoài.
- **Độ chính xác trả lời chưa tính lỗi nghe**, vì câu hỏi được đưa vào bằng chữ.
- **VietNote có thể đã được huấn luyện trên ViMedCSS**, nên số ở tập `hard` đáng tin hơn tập `test`.
- **Câu trả lời được chấm bằng từ khóa.** Cách này có thể chấm đúng cho câu trả lời sai. Ví dụ, một câu của chế độ Kỹ hơn kết luận sai là 9 tháng nhưng vẫn được tính đúng, vì trong lời giải có cụm "06 tháng".
- **Bộ câu hỏi do AI soạn, chủ dự án duyệt.** Cách xếp tài liệu vào prompt được chọn trên một nửa bộ này, nên kết quả có thể hơi đẹp.

## Dự án đã làm được gì

### Quyết định dựa trên số đo

| Vấn đề | Đã làm | Kết quả đo được |
| --- | --- | --- |
| Nhận dạng thuật ngữ tiếng Anh trong câu tiếng Việt còn kém | So VietNote với Zipformer-vi, chọn VietNote | Đúng thuật ngữ trên ViMedCSS hard: 18,7% → **25,1%**; WER giảm 4,0 điểm % |
| Cần dành GPU cho LLM | Chạy nhận dạng bằng bản int8 trên CPU | 279 MB → **88 MB**, nhanh khoảng 40 lần thời gian thực; đổi lại WER tăng 0,6–1,0 điểm % |
| Nén model có thể làm hỏng chất lượng | So nén per-tensor với per-channel | Per-tensor đẩy WER lên 76–82%; per-channel cho WER bằng bản int8 của tác giả |
| Chờ hết câu làm phản hồi chậm | Soạn trước từ 0,3 giây im lặng | Biết câu hỏi sớm hơn khoảng **0,38 giây**, WER không kém đi |
| Tìm sai điều luật | Đổi embedding từ e5-small sang bge-m3 | Điều đúng có trong 3 đoạn đầu: 85,5% → **91,8%** ¹ |
| Model 1,7B bỏ sót thông tin trong prompt | Đặt đoạn khớp nhất sát câu hỏi | Trả lời đúng: 66% → **79%** ¹ |
| Muốn model 1,7B tính toán tốt hơn | Fine-tune LoRA hai lần | Câu nhiều bước 15% → 34%, nhưng từ chối nhầm 2% → 18%, nên **không dùng** |

¹ Đo trên bộ câu hỏi đầu tiên, nhỏ hơn bộ 300 câu hiện tại, nên không so trực tiếp với phần Kết quả đánh giá. Chi tiết ở [docs/THU_NGHIEM.md](docs/THU_NGHIEM.md).

### Giá trị mang lại

- **Chạy được trên phần cứng phổ thông.** Một laptop 4 GB VRAM đủ cho cả chuỗi nghe, tìm, trả lời và đọc, với phản hồi quanh 1,1 giây ở chế độ Nhanh.
- **Giữ dữ liệu trên máy.** Không cần khóa API và không có phí theo lượt gọi.
- **Kiểm chứng được câu trả lời.** Nguồn được dẫn tới từng điều luật. Trên bộ đánh giá, điều đúng có trong ba đoạn đầu ở 92,9% câu một bước.
- **Dùng lại được cho lĩnh vực khác.** Đổi thư mục tài liệu là đổi nội dung, không phải huấn luyện lại.
- **Có mốc để so sánh.** Bộ 300 câu hỏi, mã đo và số liệu đều nằm trong repo, gồm cả những hướng không thành công.

Dự án chưa được triển khai cho người dùng, nên chưa có số liệu về thời gian tiết kiệm hay mức độ hài lòng.

## Đã thử và bỏ

| Hướng đã thử | Vì sao bỏ |
| --- | --- |
| Ghép hai model nhận dạng | Trên 100 câu thử, WER bằng đúng bản chỉ dùng VietNote; khoảng tin cậy của mức chênh chứa 0 |
| `qwen3:4b` | Lộ phần suy nghĩ bằng tiếng Anh dù đã tắt |
| Tự nén int8 per-tensor | Model bỏ dở câu giữa chừng. Nén per-channel thì ổn |
| Agent tự gọi công cụ tra cứu và máy tính (4B) | Đúng 11/20 câu nhiều bước, không hơn khi không có công cụ (10–13/20 qua ba lần chạy). Mỗi lần gọi thêm khoảng 2 giây. Lỗi nằm ở khâu hiểu quy định, không phải phép tính |
| Tự viết lại câu hỏi và tra lại (4B) | Không cứu được câu nào trong 85 câu có đáp án của bộ lúc đó; câu ngoài phạm vi có lúc chờ tới 15 giây |
| Smart Turn v3 để đoán hết câu | Chấm "đã xong" cho 70–75% chỗ nghỉ giữa câu, và chỉ cho 13/20 câu đã trọn vẹn. Thay bằng cách soạn trước câu trả lời |
| Hotword lấy từ tài liệu | 100 cụm từ không làm giảm lỗi nghe trên 260 câu do TTS đọc; lỗi còn lại chủ yếu là mất số và nhầm từ thông thường |
| BM25 trộn với embedding | Không giúp ổn định |
| Reranker | Bản tốt nhất thêm khoảng 1,4 giây mỗi câu trên CPU; đổi sang bge-m3 cải thiện tương đương mà chỉ mất khoảng 20 ms |
| Fine-tune bản 1,7B | Từ chối nhầm câu có đáp án tăng từ 2% lên 18% ([chi tiết](docs/THU_NGHIEM.md)) |
| Đo thời gian chờ bằng chính VAD | Số đẹp nhưng sai, vì VAD tự báo điểm hết câu. Báo cáo dùng năng lượng âm thanh làm mốc độc lập |

## Tài liệu tra cứu

### Dùng tài liệu của bạn

1. Tạo thư mục con trong `tai_lieu/` và đặt file `.md` hoặc `.txt` (UTF-8) vào đó. Nên dùng tiêu đề Markdown, vì trợ lý cắt đoạn theo tiêu đề và dùng chúng làm tên nguồn.
2. Sửa [config.toml](config.toml):

   ```toml
   [rag]
   folder = "tai_lieu/ten_thu_muc"
   ```

3. Khởi động lại để lập chỉ mục:

   ```powershell
   docker compose restart agent
   ```

Nếu thư mục rỗng, trợ lý trả lời tự do bằng kiến thức của model, không có nguồn và dễ sai hơn.

### Bộ quy định lao động

`tai_lieu/lao_dong/` gồm Bộ luật Lao động, Luật Bảo hiểm xã hội, Luật Việc làm và các nghị định 145/2020, 135/2020, 399/2026, lấy từ nguồn chính thức của Chính phủ và tách theo điều. Hiệu lực được rà soát ngày 28/12/2026:

- Mức lương tối thiểu trong bộ này áp dụng từ 01/01/2027.
- Từ 01/03/2027, các Luật 52/2026/QH16 và 53/2026/QH16 sửa ba luật trên. **Phải cập nhật bộ tài liệu trước ngày đó.**
- Nghị định 145/2020 chưa có bản hợp nhất, nên tên cơ quan và thẩm quyền có thể đã cũ.

Nguồn và những phần đã bỏ được ghi trong [nguon.json](tai_lieu/lao_dong/nguon.json). Lệnh tạo lại cần `pdftotext`, có trong Git for Windows:

```powershell
uv run python scripts/build_luat.py
```

## Dùng trên điện thoại

Trình duyệt chỉ cho dùng mic trên HTTPS, nên điện thoại kết nối qua [Tailscale](https://tailscale.com). Cách này không mở cổng nào ra Internet.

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

**Lỗi `DNS_PROBE_FINISHED_NXDOMAIN`** thường là do Tailscale trên điện thoại đã tắt. Trên Xiaomi, nút dọn ứng dụng gần đây tắt luôn Tailscale: hãy khóa ứng dụng ở màn hình đó, bật Tự khởi động và để pin ở mức Không hạn chế.

**Về riêng tư:** bật HTTPS Certificates sẽ đưa tên máy và tên mạng tailnet vào nhật ký chứng chỉ công khai. Nội dung trò chuyện vẫn chỉ đi trong mạng Tailscale của bạn.

</details>

## Phát triển

### Chạy không cần container agent

Nếu bản Docker đang chạy, dừng nó trước để giải phóng cổng 8000. Sau đó mở cổng giọng đọc và chạy máy chủ:

```powershell
docker compose -f compose.yaml -f compose.dev.yaml up -d tts
```

```powershell
uv run python -m agent.server
```

Hỏi đáp bằng dòng lệnh; câu trả lời được ghi ra file WAV:

```powershell
uv run python -m agent.cli cau_hoi.wav tra_loi.wav
```

```powershell
uv run python -m agent.cli --text "Thử việc tối đa bao lâu?" --mode quality tra_loi.wav
```

### Kiểm thử

```powershell
uv run ruff check
```

```powershell
uv run pytest
```

Test tích hợp cần model, Ollama và cổng giọng đọc của `compose.dev.yaml`:

```powershell
uv run pytest -m integration
```

Mỗi lần push lên `main` hoặc mở pull request, [GitHub Actions](.github/workflows/ci.yml) chạy `ruff`, `pytest` với model VAD và bge-m3 thật, kiểm tra báo cáo khớp số liệu JSON, rồi build Docker. Test tích hợp và phép đo độ trễ chỉ chạy trên laptop vì cần Ollama, giọng đọc và GPU.

15 tài liệu trong `tests/tai_lieu_mau/` và 20 câu hỏi trong `tests/cau_hoi_tai_lieu.json` do AI soạn, dùng cho CI và phép đo độ trễ.

<details>
<summary><b>Chạy lại toàn bộ phép đo</b></summary>

Cần khoảng 3,5 GB dữ liệu trong `data/`. Phép nhận dạng bị ngắt thì chạy lại sẽ làm tiếp. Thêm `--limit 20` vào phép đo nhận dạng để chạy thử nhanh.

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

</details>

<details>
<summary><b>Giao thức WebSocket <code>/ws</code></b></summary>

| Chiều | Dạng | Nội dung |
| --- | --- | --- |
| Trình duyệt → máy chủ | Nhị phân | PCM16, 16 kHz, một kênh |
| Trình duyệt → máy chủ | JSON | `start`, `mic_off`, `stop`, `text`, `mode`, `played` |
| Máy chủ → trình duyệt | JSON | `state`, `speech`, `transcript`, `token`, `sources`, `audio_end`, `stopped`, `timing`, `error` |
| Máy chủ → trình duyệt | Nhị phân | 8 byte đầu là `turn_id` và tần số lấy mẫu (uint32 little-endian), tiếp theo là PCM16 |

Ví dụ gửi một câu hỏi bằng chữ: `{"type": "text", "text": "Thử việc tối đa bao lâu?"}`

</details>

### Cấu trúc thư mục

```text
agent/       Trợ lý: máy chủ, phiên, nghe, tìm tài liệu, trả lời, đọc
web/         Giao diện trình duyệt
tai_lieu/    Tài liệu để tra cứu
eval/        Mã đo, bộ câu hỏi, số liệu và báo cáo
finetune/    Dữ liệu và mã của thử nghiệm fine-tune
scripts/     Tải model, tạo bộ quy định lao động
tests/       Kiểm thử và tài liệu mẫu
docs/        Ghi chép thử nghiệm và ảnh giao diện
```

## Hướng phát triển

Các việc dưới đây xuất phát từ những giới hạn đã đo, chưa có cam kết về thời gian:

1. Đo với người dùng thật, tính cả lỗi nghe trong độ chính xác của câu trả lời.
2. Đo độ trễ ngay trên bộ quy định lao động.
3. Chấm câu trả lời chặt hơn từ khóa, nhất là câu nhiều bước.
4. Soạn một bộ câu hỏi riêng để chọn cách làm, tách khỏi bộ dùng để báo cáo.
5. Cập nhật luật có hiệu lực từ 01/03/2027.

## Giấy phép

- Mã nguồn theo [giấy phép MIT](LICENSE).
- Model và dữ liệu có giấy phép riêng, liệt kê trong [LICENSES.md](LICENSES.md). **Model nhận dạng giọng nói chỉ cho dùng phi thương mại**, nên cả hệ thống ở cấu hình mặc định cũng vậy.
