"""Sinh báo cáo và biểu đồ từ các file JSON trong eval/results. Mọi con số đều lấy từ đó, không gõ tay.

    uv run python -m eval.report
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from agent.config import ROOT, load_config
from eval.common import RESULTS, utf8
from eval.data import EMPTY, NOISES

INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
NAMES = {
    "vietnote-int8": "VietNote int8 (bản của tác giả)", "vietnote-fp32": "VietNote fp32",
    "vietnote-pt": "VietNote int8 tự nén, per-tensor", "vietnote-pc": "VietNote int8 tự nén, per-channel",
    "zipformer": "Zipformer-vi 30M int8",
}
SPLITS = {"test": "ViMedCSS test", "hard": "ViMedCSS hard", "fleurs": "FLEURS vi"}
SETS = {"short": "Câu ngắn (tối đa 5 giây)", "vimedcss": "ViMedCSS", "fleurs": "FLEURS vi"}
STAGES = {"wait": "Chờ hết câu, gửi nhận", "asr": "Nghe (ASR)", "rag": "Tìm tài liệu", "llm_token": "LLM: chữ đầu",
          "llm_sentence": "LLM: đủ câu đầu", "tts": "Đọc (TTS)"}
TARGET_CUT = 5  # % câu ngắn được phép bị cắt ngang
MODES = {"fast": "Nhanh", "quality": "Kỹ hơn"}


def num(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def signed(x: float) -> str:
    return ("+" if x > 0 else "−" if x < 0 else "") + num(abs(x))


def ci(s: dict) -> str:
    return f"{num(s['value'])}% ({num(s['low'])}–{num(s['high'])})"


def change(d: dict) -> str:
    return f"{signed(d['value'])} ({signed(d['low'])} đến {signed(d['high'])})"


def verdict(d: dict) -> str:
    if d["low"] <= 0 <= d["high"]:
        return "chưa thấy khác biệt rõ"
    return "cao hơn" if d["value"] > 0 else "thấp hơn"


def table(head: list[str], rows: list[list[str]]) -> str:
    lines = [head, ["---"] + ["---:"] * (len(head) - 1), *rows]
    return "\n".join("| " + " | ".join(r) + " |" for r in lines) + "\n"


def axes(width: float, height: float, columns: int = 1):
    plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
                         "axes.edgecolor": GRID, "axes.titlesize": 11, "axes.titlelocation": "left"})
    fig, found = plt.subplots(1, columns, figsize=(width, height), layout="constrained", squeeze=False)
    for ax in found[0]:
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0)
        ax.set_axisbelow(True)
    return fig, found[0]


def finish(fig, name: str) -> None:
    fig.savefig(RESULTS / f"{name}.png", dpi=160, facecolor="white")
    plt.close(fig)


def asr_section(data: dict) -> str:
    shown = [m for m in ("vietnote-int8", "zipformer") if m in data["models"]]
    fig, (left, right) = axes(9, 3.4, 2)
    for ax, key, splits, title in ((left, "wer", SPLITS, "Tỷ lệ lỗi từ, WER (%), thấp là tốt"),
                                   (right, "terms", ("test", "hard"), "Đúng thuật ngữ tiếng Anh (%), cao là tốt")):
        for k, model in enumerate(shown):
            y = [i + (k - 0.5) * 0.28 for i in range(len(splits))]
            s = [data["models"][model][x][key] for x in splits]
            ax.hlines(y, [v["low"] for v in s], [v["high"] for v in s], color=SERIES[k], lw=2)
            ax.plot([v["value"] for v in s], y, "o", ms=8, color=SERIES[k], mec="white", mew=1.5, label=NAMES[model])
            for yy, v in zip(y, s, strict=True):
                ax.annotate(num(v["value"]), (v["high"], yy), xytext=(6, 0), textcoords="offset points",
                            va="center", color=INK, fontsize=9)
        ax.set_yticks(range(len(splits)), [SPLITS[x] for x in splits])
        ax.set_ylim(len(splits) - 0.5, -0.5)
        ax.set_xlim(left=0)
        ax.margins(x=0.12)
        ax.grid(axis="x", color=GRID)
        ax.set_title(title)
    fig.legend(*left.get_legend_handles_labels(), loc="outside lower left", ncols=2, frameon=False)
    finish(fig, "asr")

    rows = [[NAMES[m], *(ci(data["models"][m][s]["wer"]) for s in SPLITS),
             *(ci(data["models"][m][s]["terms"]) for s in ("test", "hard"))] for m in shown]
    sizes = "; ".join(f"{SPLITS[s]} {v['clips']} câu, {num(v['hours'])} giờ" for s, v in data["splits"].items())
    terms = "; ".join(f"{SPLITS[s]} {data['splits'][s]['terms_scored']}/{data['splits'][s]['terms_labelled']}"
                      for s in ("test", "hard"))
    lines = []
    for s in SPLITS:
        d = data["differences"].get("zipformer - vietnote-int8", {}).get(s)
        if d:
            lines.append(f"- {SPLITS[s]}: WER của Zipformer-vi {verdict(d['wer'])} so với VietNote, "
                         f"chênh {change(d['wer'])} điểm %.")
    return f"""## 1. Nhận dạng giọng nói

Trong ngoặc là khoảng tin cậy 95%, lấy mẫu lại theo câu. {sizes}.

![WER và tỷ lệ đúng thuật ngữ](asr.png)

{table(["Model", *(f"WER {x}" for x in SPLITS.values()), "Thuật ngữ, test", "Thuật ngữ, hard"], rows)}
{chr(10).join(lines)}

Số thuật ngữ được chấm trên số được gán nhãn: {terms}. Nhãn không xuất hiện nguyên văn trong câu chuẩn thì không chấm.

**Đọc các số này cho đúng:**

- VietNote có thể đã được huấn luyện trên ViMedCSS. Tỷ lệ đúng thuật ngữ của nó ở tập `test` chênh nhiều so với tập
  `hard`, còn Zipformer-vi chênh ít hơn nhiều. Vì vậy số ở `hard` đáng tin hơn số ở `test`.
- FLEURS có trong dữ liệu huấn luyện của cả hai model: VietNote ghi rõ là phần train, Zipformer-vi không nói phần nào. Ở
  đây đo phần test, nhưng cùng nguồn và cùng kiểu đọc, nên WER ở đó đẹp hơn khi gặp giọng mới.
- Một số clip ViMedCSS có vẻ bị cắt mất vài từ cuối so với câu chuẩn, làm WER của mọi model cao hơn thực tế.
- Đã bỏ {len(EMPTY)} clip của tập `test` không có tiếng ngay từ bộ gốc (dài 0 giây hoặc toàn số 0).
- ViMedCSS chỉ có chủ đề y tế. Kết quả không nói trước được các từ như "wifi" hay "docker".
"""


def quantize_section(speed: dict, asr: dict | None) -> str:
    base = "vietnote-fp32"
    rows = []
    for m in ("vietnote-fp32", "vietnote-int8", "vietnote-pt", "vietnote-pc"):
        s = speed["models"][m]
        row = [NAMES[m], num(s["mb"], 0), num(s["rtf"], 3), num(s["p50_ms"], 0), num(s["p95_ms"], 0)]
        for split in SPLITS:
            row.append(ci(asr["models"][m][split]["wer"]) if asr and m in asr["models"] else "chưa đo")
        rows.append(row)
    note = ""
    if asr and {"vietnote-pt", "vietnote-pc", base} <= asr["models"].keys():
        pt, pc, fp = (asr["models"][m] for m in ("vietnote-pt", "vietnote-pc", base))
        worst = {n: max(x[s]["wer"]["value"] - fp[s]["wer"]["value"] for s in SPLITS)
                 for n, x in (("per-tensor", pt), ("per-channel", pc))}
        note = ("Mức tăng WER lớn nhất so với fp32 trong ba tập: " + "; ".join(
            f"{n} {signed(v)} điểm %" for n, v in worst.items()) + ".\n")
    return f"""## 2. Lượng tử hóa

RTF là thời gian xử lý chia cho độ dài âm thanh, đo trên {speed["clips"]} clip ({num(speed["audio_seconds"] / 60)} phút),
CPU, {speed["threads"]} luồng, các model chạy xen kẽ trên từng câu.

{table(["Bản", "Dung lượng (MB)", "RTF", "p50 (ms)", "p95 (ms)", *(f"WER {x}" for x in SPLITS.values())], rows)}
{note}
Tác giả VietNote cảnh báo nén per-tensor làm hỏng bản *streaming*; phép đo này kiểm tra điều đó trên bản *offline*. Bản
per-channel dùng đúng cách nén của tác giả.
"""


def noise_section(data: dict) -> str:
    fig, (ax,) = axes(6.4, 3.6)
    snrs = [20, 10, 5]
    clean = data["clean"]["wer"]["value"]
    ax.axhline(clean, color=MUTED, lw=1.5, ls=(0, (4, 3)))
    ax.annotate(f"Bản sạch {num(clean)}", (0.5, clean), xytext=(0, -5), textcoords="offset points", va="top", ha="center",
                color=MUTED, fontsize=9)
    for k, (name, label) in enumerate(NOISES.items()):
        s = [data["noise"][name][str(x)]["wer"] for x in snrs]
        x = [i + (k - 1) * 0.05 for i in range(3)]
        ax.vlines(x, [v["low"] for v in s], [v["high"] for v in s], color=SERIES[k], lw=1.2, alpha=0.6)
        ax.plot(x, [v["value"] for v in s], "-o", color=SERIES[k], lw=2, ms=8, mec="white", mew=1.5,
                label=label.capitalize())
    ax.set_xticks(range(3), [f"{x} dB" for x in snrs])
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color=GRID)
    ax.set_xlabel("SNR (càng thấp càng ồn)")
    ax.set_title("WER khi trộn tiếng ồn (%)")
    fig.legend(loc="outside lower left", ncols=3, frameon=False)
    finish(fig, "noise")
    rows = [["Sạch", "", ci(data["clean"]["wer"]), "", ci(data["clean"]["terms"])]]
    for name, label in NOISES.items():
        for x in snrs:
            r = data["noise"][name][str(x)]
            rows.append([label.capitalize(), f"{x} dB", ci(r["wer"]), change(r["wer_change"]), ci(r["terms"])])
    return f"""## 3. Tiếng ồn

{data["clips"]} câu ViMedCSS cố định, trộn tiếng ồn từ bộ DEMAND, nhận dạng bằng VietNote int8. Thay đổi được tính so với
bản sạch trên cùng các câu.

![WER khi có tiếng ồn](noise.png)

{table(["Môi trường", "SNR", "WER", "Thay đổi (điểm %)", "Đúng thuật ngữ"], rows)}
SNR tính theo công suất trung bình của cả câu. Tiếng ồn được trộn bằng máy tính, không gồm tiếng vang hay giọng nói to lên
khi ở chỗ ồn.
"""


def endpoint_section(data: dict, chosen: float) -> str:
    fig, (ax,) = axes(6.4, 3.6)
    for k, (key, label) in enumerate(SETS.items()):
        t = data["sets"][key]["thresholds"]
        x = [float(v) for v in t]
        ax.plot(x, [v["cut"]["value"] for v in t.values()], "-o", color=SERIES[k], lw=2, ms=8, mec="white", mew=1.5,
                label=label)
    ax.axvline(chosen, color=MUTED, lw=1.5, ls=(0, (4, 3)))
    ax.annotate(f"Đang dùng {num(chosen)} giây", (chosen, 1), xycoords=("data", "axes fraction"), xytext=(6, -4),
                textcoords="offset points", va="top", color=MUTED, fontsize=9)
    ax.set_ylim(0, 100)
    ax.set_xticks(x, [num(v) for v in x])
    ax.grid(axis="y", color=GRID)
    ax.set_xlabel("Ngưỡng im lặng (giây)")
    ax.set_title("Câu bị cắt ngang (%)")
    fig.legend(loc="outside lower left", ncols=3, frameon=False)
    finish(fig, "endpoint")
    missed = max(v["missed"] for s in data["sets"].values() for v in s["thresholds"].values())
    first = data["sets"]["short"]["thresholds"]
    best = next((float(t) for t, v in first.items() if v["cut"]["value"] <= TARGET_CUT), float(list(first)[-1]))
    rows = [[num(float(t)), *(ci(data["sets"][s]["thresholds"][t]["cut"]) for s in SETS),
             f"{num(first[t]['wait_p50'], 2)} / {num(first[t]['wait_p95'], 2)}"] for t in first]
    sizes = "; ".join(f"{SETS[k].lower() if k == 'short' else SETS[k]}: {v['clips']} câu, "
                      f"trung bình {num(v['mean_seconds'])} giây" for k, v in data["sets"].items())
    return f"""## 4. Ngưỡng im lặng

Câu bị tính là cắt ngang khi VAD báo hết câu nhiều hơn một lần trong một clip. {sizes[0].upper() + sizes[1:]}.

![Tỷ lệ câu bị cắt ngang theo ngưỡng](endpoint.png)

{table(["Ngưỡng (giây)", *SETS.values(), "Chờ p50 / p95 (giây)"], rows)}
Thời gian chờ đo trên câu ngắn, từ khung cuối còn tiếng tới lúc VAD báo hết câu. Có tối đa {missed} clip trong một ô bị VAD
bỏ sót hẳn, vì clip rỗng hoặc thu quá nhỏ; các clip đó không tính vào tỷ lệ.

Trợ lý đang dùng ngưỡng **{num(chosen)} giây**. Quy tắc chọn là ngưỡng nhỏ nhất cắt ngang không quá {TARGET_CUT}% câu ngắn;
theo số liệu này là {num(best)} giây. Các clip là lời giảng và câu đọc, dài và nhiều chỗ nghỉ hơn câu hỏi cho
trợ lý, nên tỷ lệ tuyệt đối ở đây có thể cao hơn khi dùng thật. Điều đáng xem là đường cong giảm nhanh tới đâu.
"""


def latency_section(data: dict) -> str:
    modes = [m for m in MODES if m in data["modes"]]
    fig, (ax,) = axes(9, 0.9 + 0.75 * len(modes) + 0.6)
    for y, mode in enumerate(modes):
        stages, left = data["modes"][mode]["stages"], 0.0
        for k, stage in enumerate(STAGES):
            if stage not in stages:
                continue
            width = stages[stage]["mean"] / 1000
            ax.barh(y, width, left=left, height=0.42, color=SERIES[k], edgecolor="white", lw=1.5,
                    label=STAGES[stage] if y == 0 else None)
            left += width
        ax.annotate(f"{num(left, 2)} giây", (left, y), xytext=(6, 0), textcoords="offset points", va="center")
    ax.set_yticks(range(len(modes)), [MODES[m] for m in modes])
    ax.set_ylim(len(modes) - 0.5, -0.5)
    ax.margins(x=0.12)
    ax.grid(axis="x", color=GRID)
    ax.xaxis.set_major_formatter(lambda v, _: num(v))
    ax.set_xlabel("Giây, trung bình các lượt")
    ax.set_title("Từ lúc ngừng nói tới tiếng trả lời đầu tiên")
    fig.legend(loc="outside lower left", ncols=3, frameon=False)
    finish(fig, "latency")
    parts = [f"## 5. Độ trễ cả hệ thống\n\nCâu hỏi gửi theo thời gian thực qua WebSocket thật, tới máy chủ chạy trực tiếp "
             f"trên Windows. GPU: {data['gpu']} trống lúc kết thúc phép đo. Ngưỡng im lặng "
             f"{num(data['min_silence_ms'] / 1000)} giây.\n\n![Độ trễ theo khâu](latency.png)\n"]
    head = ["Khâu, p50 / p95 (ms)", *(MODES[m] for m in modes)]
    rows = []
    for stage, label in STAGES.items():
        rows.append([label, *(f"{num(s['p50'], 0)} / {num(s['p95'], 0)}" if (s := data["modes"][m]["stages"].get(stage))
                              else "" for m in modes)])
    totals = [data["modes"][m]["total"] for m in modes]
    rows.append(["**Tổng**", *(f"**{num(t['p50'], 0)} / {num(t['p95'], 0)}**" for t in totals)])
    rows.append(["Số lượt (hỏng)", *(f"{data['modes'][m]['turns']} ({data['modes'][m]['failed']})" for m in modes)])
    rows.append(["Phần model trên GPU", *(f"{data['modes'][m]['gpu_percent']}%" for m in modes)])
    parts.append(table(head, rows))
    parts.append("Câu hỏi do TTS đọc, nên phép đo này chỉ nói về tốc độ, không nói về độ chính xác nghe. Số đo không gồm "
                 "mic, loa, trình duyệt và mạng ngoài; dùng qua điện thoại sẽ chậm hơn.\n")
    if early := data.get("early_silence_ms"):
        parts.append(f"Trợ lý bắt đầu nghe và soạn câu trả lời ngay khi im lặng {num(early / 1000)} giây, nhưng chỉ phát sau khi đủ "
                     "ngưỡng. Vì vậy các khâu của LLM ở bảng trên gồm cả phần chờ đủ ngưỡng còn lại.\n")
    return "\n".join(parts)


def rag_section(data: dict) -> str:
    r, modes = data["retrieval"], data["modes"]
    rows = [[label, *(ci(d[key]) for d in modes.values())] for key, label in (
        ("correct", "Trả lời đúng"), ("false_refusal", "Từ chối nhầm câu có đáp án"),
        ("refused", "Từ chối đúng câu ngoài phạm vi"), ("steps", "Đúng câu nhiều bước"))]
    return f"""## 6. Trả lời theo tài liệu

Bộ câu hỏi về quy định lao động do AI soạn, **chưa có người duyệt**: {data["questions"]} câu một bước, {data["outside"]} câu ngoài phạm vi,
{data["steps"]} câu nhiều bước (phải áp dụng quy định vào số liệu của người hỏi). Câu hỏi đưa vào bằng chữ, nên chưa tính lỗi nghe.

**Tìm tài liệu**, {r["passages"]} đoạn, lấy {r["top_k"]} đoạn, chạy CPU: đúng điều luật đứng đầu {ci(r["top1"])}; đúng điều luật có trong kết quả
{ci(r["found"])}, riêng câu nhiều bước {ci(r["steps_found"])}; ngưỡng điểm chặn được {ci(r["blocked"])} câu ngoài phạm vi, phần còn lại do LLM từ chối.

{table(["Câu trả lời", *(MODES[m] for m in modes)], rows)}
Model 4B trả lời hơi khác nhau giữa các lần chạy, nên số câu đúng dao động vài câu.

Câu trả lời được chấm bằng từ khóa: có đủ con số hoặc cụm từ cần có là đúng. Cách này không bắt được phần nói thừa bị sai. Cách
xếp tài liệu vào prompt được chọn trên một nửa bộ câu hỏi này, nên số ở đây có thể hơi đẹp.
"""


def read(name: str) -> dict | None:
    path = Path(RESULTS / f"{name}.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def readme_block(asr: dict, noise: dict, endpoint: dict, latency: dict, rag: dict, chosen: float) -> str:
    v, z = (asr["models"][m] for m in ("vietnote-int8", "zipformer"))
    rows = [[f"WER, {SPLITS[s]}", ci(v[s]["wer"]), ci(z[s]["wer"])] for s in SPLITS]
    rows += [[f"Đúng thuật ngữ tiếng Anh, {SPLITS[s]}", ci(v[s]["terms"]), ci(z[s]["terms"])] for s in ("test", "hard")]
    speed = [[MODES[m], f"{num(t['p50'] / 1000, 2)} giây", f"{num(t['p95'] / 1000, 2)} giây"]
             for m, d in latency["modes"].items() for t in [d["total"]]]
    worst = noise["noise"]["PCAFETER"]["5"]["wer_change"]
    cut = endpoint["sets"]["short"]["thresholds"][str(chosen)]["cut"]
    answers = [[MODES[m], ci(d["correct"]), ci(d["refused"]), ci(d["steps"])] for m, d in rag["modes"].items()]
    return (table(["Nhận dạng", "VietNote int8 (đang dùng)", "Zipformer-vi int8"], rows) + "\n"
            + table(["Từ lúc ngừng nói tới tiếng đầu tiên", "p50", "p95"], speed) + "\n"
            + table(["Trả lời theo quy định lao động", "Đúng", "Từ chối đúng câu ngoài phạm vi", "Đúng câu nhiều bước"],
                    answers) + "\n"
            + f"- Tiếng ồn quán ăn ở SNR 5 dB làm WER đổi {change(worst)} điểm %.\n"
            + f"- Ngưỡng im lặng {num(chosen)} giây cắt ngang {ci(cut)} câu ngắn.\n")


def update_readme(block: str) -> None:
    path = ROOT / "README.md"
    head, begin, rest = path.read_text(encoding="utf-8").partition("<!-- ket-qua: eval/report.py ghi -->\n")
    _, end, tail = rest.partition("<!-- het-ket-qua -->")
    if not begin or not end:
        raise SystemExit("README.md thiếu dấu ket-qua / het-ket-qua")
    path.write_text(f"{head}{begin}{block}{end}{tail}", encoding="utf-8", newline="\n")
    print("đã cập nhật bảng trong README.md")


def main() -> None:
    utf8()
    asr, speed, noise, endpoint, latency, rag = (
        read(n) for n in ("asr", "quantize", "noise", "endpoint", "latency", "rag"))
    sections = [
        asr and asr_section(asr),
        speed and quantize_section(speed, asr),
        noise and noise_section(noise),
        endpoint and endpoint_section(endpoint, load_config().vad.min_silence),
        latency and latency_section(latency),
        rag and rag_section(rag),
    ]
    missing = [n for n, s in zip(("nhận dạng", "lượng tử hóa", "tiếng ồn", "ngưỡng im lặng", "độ trễ", "trả lời"),
                                 sections, strict=True) if not s]
    head = "# Báo cáo đo kiểm\n\nFile này do `eval/report.py` sinh ra từ các file JSON cùng thư mục, đừng sửa tay.\n"
    if asr and asr["limit"]:
        head += f"\n> **Bản chạy thử:** mỗi bộ dữ liệu nhận dạng chỉ lấy {asr['limit']} câu.\n"
    if missing:
        head += f"\n> Chưa có số liệu: {', '.join(missing)}.\n"
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "BAO_CAO.md"
    out.write_text("\n".join([head, *(s for s in sections if s)]), encoding="utf-8", newline="\n")
    print(f"đã ghi {out}")
    if not missing and not asr["limit"]:  # bản chạy thử không được ghi đè số thật trong README
        update_readme(readme_block(asr, noise, endpoint, latency, rag, load_config().vad.min_silence))


if __name__ == "__main__":
    main()
