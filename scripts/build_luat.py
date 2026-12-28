"""Tạo tai_lieu/lao_dong từ văn bản đăng Công báo: tải PDF đã ghim SHA-256, tách theo điều, ghi Markdown.

    uv run python scripts/build_luat.py

Cần lệnh `pdftotext` (có sẵn trong Git for Windows). Đừng sửa tay các file sinh ra: hãy sửa ở đây rồi chạy lại.
Văn bản hết hiệu lực hoặc được sửa đổi thì cập nhật SOURCES; `note` và `skip` được chép vào nguon.json.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDFS = ROOT / "data" / "luat"
OUT = ROOT / "tai_lieu" / "lao_dong"
CDN = "https://congbaocdn.chinhphu.vn/"
CHECKED = "2026-12-28"  # ngày rà soát hiệu lực gần nhất

TIME_PAY = "tiền lương giờ thực trả của công việc đang làm vào ngày làm việc bình thường"
ITEM_PAY = "đơn giá tiền lương sản phẩm của ngày làm việc bình thường"


def night_overtime(pay: str, daytime: str, count: str) -> str:
    return (f"Tiền lương làm thêm giờ vào ban đêm = [{pay} × mức ít nhất 150% hoặc 200% hoặc 300% + {pay} × "
            f"mức ít nhất 30% + 20% × {daytime} của ngày làm việc bình thường hoặc của ngày nghỉ hằng tuần hoặc của "
            f"ngày nghỉ lễ, tết, ngày nghỉ có hưởng lương] × {count} làm thêm vào ban đêm.")


@dataclass(frozen=True)
class Source:
    name: str  # tên file và khóa trong nguon.json
    title: str  # tiêu đề đọc được bằng giọng nói, đứng đầu mọi đoạn
    number: str
    effective: str
    pdfs: list[tuple[str, str]]  # (đường dẫn trên CDN Công báo, SHA-256)
    articles: int  # số điều của văn bản, để biết khi tách sót
    note: str = ""
    skip: dict[str, str] = field(default_factory=dict)  # "12-36" -> lý do
    formulas: dict[int, list[str]] = field(default_factory=dict)  # công thức dàn nhiều cột, viết lại thành một dòng
    amend: list[tuple[int, str, str, str]] = field(default_factory=list)  # (điều, chữ cũ, chữ mới, căn cứ)


SOURCES = [
    Source(
        "bo_luat_lao_dong", "Bộ luật Lao động", "18/VBHN-VPQH (hợp nhất Bộ luật 45/2019/QH14)", "2021-01-01",
        [("180507251028987904/2026/3/5/468971-1772684381_v1_1772690833_signed.pdf",
          "9f0ead44c45112ca46882b01036179c23772d1494f7af32024c07f2366a62d27")], 220,
        note="Đã gồm sửa đổi của các Luật 71/2025/QH15, 113/2025/QH15, 124/2025/QH15. Luật 52/2026/QH16 sửa tiếp từ "
             "2027-03-01 (thêm ngày nghỉ 27/7 và 24/11, cho thuê lại lao động...), chưa đưa vào.",
        skip={"219": "sửa luật khác; phần về lương hưu đã được Luật Bảo hiểm xã hội 2024 thay"}),
    Source(
        "luat_bao_hiem_xa_hoi", "Luật Bảo hiểm xã hội", "41/2024/QH15", "2025-07-01",
        [("https://datafiles.chinhphu.vn/cpp/files/vbpq/2024/9/41-2024-qh15.pdf",
          "d46db2fcf0a62e8d788f99612071c881bbba0e00ec1992691f615fd1832ce8e8")], 141,
        note="Tự hợp nhất sửa đổi của các Luật 73, 84, 113 và 142/2025/QH15, xem mục sua_doi. Luật 53/2026/QH16 sửa "
             "tiếp từ 2027-03-01, chưa đưa vào.",
        skip={"139": "sửa luật khác"},
        amend=[
            (16, "thanh tra chuyên ngành về đóng bảo hiểm xã hội, bảo hiểm thất nghiệp, bảo hiểm y tế; ", "",
             "điểm s khoản 1 Điều 62 Luật 84/2025/QH15"),
            (17, " Thanh tra chuyên ngành về đóng bảo hiểm xã hội, bảo hiểm thất nghiệp, bảo hiểm y tế.", "",
             "điểm s khoản 1 Điều 62 Luật 84/2025/QH15"),
            (136, "5. Kiểm tra, thanh tra, xử lý", "5. Kiểm tra, xử lý", "điểm s khoản 1 Điều 62 Luật 84/2025/QH15"),
            (137, "2. Kiểm tra, thanh tra, xử lý", "2. Kiểm tra, xử lý", "điểm s khoản 1 Điều 62 Luật 84/2025/QH15"),
            (137, "đánh giá, thanh tra, kiểm tra", "đánh giá, kiểm tra", "điểm s khoản 1 Điều 62 Luật 84/2025/QH15"),
            (53, "c) Trường hợp vợ sinh đôi thì được nghỉ 10 ngày làm việc.",
             "c) Trường hợp vợ sinh đôi hoặc vợ sinh con thứ hai thì được nghỉ 10 ngày làm việc.",
             "khoản 2 Điều 29 Luật 113/2025/QH15"),
            (66, "4. Việc tính mức lương hưu hằng tháng của người lao động đủ điều kiện",
             "3a. Mức lương hưu hằng tháng của đối tượng quy định tại khoản 2 Điều 26 của Luật Nhà giáo được tính như "
             "quy định tại khoản 1 Điều này, thời gian nghỉ hưu ở tuổi thấp hơn thì không giảm tỷ lệ phần trăm hưởng "
             "lương hưu theo quy định tại khoản 3 Điều này.\n"
             "4. Việc tính mức lương hưu hằng tháng của người lao động đủ điều kiện",
             "Điều 40 Luật 73/2025/QH15"),
            (37, None, "a) Trong trường hợp người sử dụng lao động gặp khó khăn phải tạm dừng sản xuất, kinh doanh dẫn "
             "đến việc người lao động và người sử dụng lao động không có khả năng đóng bảo hiểm xã hội hoặc người sử "
             "dụng lao động được áp dụng thủ tục phục hồi theo quy định của pháp luật về phục hồi, phá sản thì được "
             "tạm dừng đóng vào quỹ hưu trí và tử tuất trong thời gian tối đa 12 tháng;",
             "khoản 2 của điều sửa đổi luật liên quan, Luật 142/2025/QH15"),
        ]),
    Source(
        "luat_viec_lam", "Luật Việc làm", "74/2025/QH15", "2026-01-01",
        [("CongBaoCP/VanBan/2025/6/45562/57700-1-2025967-96874-2025-qh15.pdf",
          "63cf9e29dc924956a1dcc6e28dab4ba9b518866241d0eaddca07f7e168761cc7")], 55,
        note="Luật 52/2026/QH16 sửa từ 2027-03-01, chưa đưa vào.",
        skip={"53": "sửa luật khác"}),
    Source(
        "nghi_dinh_145_2020", "Nghị định 145 hướng dẫn Bộ luật Lao động", "145/2020/NĐ-CP", "2021-02-01",
        [("CongBaoCP/VanBan/2020/12/32732/33806-1-20201203-1204145-2020-nd-cp.pdf",
          "3131bee5778b06390f4f62fcffb751fdd78bf14f1a834ae17e0f9c1f319ca65a"),
         ("CongBaoCP/VanBan/2020/12/32732/33809-1-20201205-1206145-2020-nd-cp.pdf",
          "38de13854df47d0e27ee497b86272f874742cea7e68f1be26d81587ff95f170b")], 115,
        note="Bản gốc năm 2020, chưa có bản hợp nhất. Tên cơ quan (Bộ, Sở Lao động...) và thẩm quyền đã đổi sau khi "
             "sắp xếp bộ máy; nội dung về thẩm quyền, thủ tục có thể không còn đúng. Không gồm phụ lục.",
        skip={"12-36": "cho thuê lại lao động: thủ tục đã đổi từ 2026-07-01 theo Nghị quyết 66.18/2026/NQ-CP",
              "114-115": "điều khoản thi hành"},
        formulas={
            55: [f"Tiền lương làm thêm giờ = {TIME_PAY} × mức ít nhất 150% hoặc 200% hoặc 300% × số giờ làm thêm.",
                 f"Tiền lương làm thêm giờ = {ITEM_PAY} × mức ít nhất 150% hoặc 200% hoặc 300% × số sản phẩm "
                 "làm thêm."],
            56: [f"Tiền lương làm việc vào ban đêm = [{TIME_PAY} + {TIME_PAY} × mức ít nhất 30%] × số giờ làm việc vào "
                 "ban đêm.",
                 f"Tiền lương làm việc vào ban đêm = [{ITEM_PAY} + {ITEM_PAY} × mức ít nhất 30%] × số sản phẩm làm vào "
                 "ban đêm."],
            57: [night_overtime(TIME_PAY, "tiền lương giờ vào ban ngày", "số giờ"),
                 night_overtime(ITEM_PAY, "đơn giá tiền lương sản phẩm vào ban ngày", "số sản phẩm")]}),
    Source(
        "nghi_dinh_135_2020", "Nghị định 135 về tuổi nghỉ hưu", "135/2020/NĐ-CP", "2021-01-01",
        [("CongBaoCP/VanBan/2020/11/32525/33432-1-20201117-1118135-2020-nd-cp.pdf",
          "0348497f54794e9b476958cb0716d00ac7847d6edfe1e5b6416acaae7478550a")], 9,
        note="Không gồm phụ lục đối chiếu tháng sinh.",
        skip={"7": "chuyển tiếp, dẫn chiếu Luật Bảo hiểm xã hội 2014 đã hết hiệu lực", "8-9": "điều khoản thi hành"}),
    Source(
        "nghi_dinh_399_2026", "Nghị định 399 về lương tối thiểu từ ngày 01/01/2027", "399/2026/NĐ-CP", "2027-01-01",
        [("180507251028987904/2026/11/11/470908-1794216502_v1_1794359009_signed.pdf",
          "5d96d400200afc6021307aa4b18ae0c08065e6e18b8f6ec2fb184aa90bbd6378")], 5,
        note="Tới hết 2026-12-31 vẫn áp dụng Nghị định 293/2025/NĐ-CP với mức thấp hơn."),
]

ARTICLE = re.compile(r"^\s*Điều (\d+)\. (.+)$")
ITEM = re.compile(r"^(\d{1,2}[a-z]?\.|[a-zđ]\d?\)|-) ")
PAGE_HEADER = re.compile(r"CÔNG BÁO/Số")
# Số chú thích của bản hợp nhất bị trích thành hai chữ số giống nhau, ví dụ "33 Khoản này được sửa đổi".
FOOTNOTE = re.compile(r"^\s{3,}(?:1|(\d)\1) (?:Luật|Khoản|Điều|Điểm) .*(?:Luật|căn cứ)")
MARKER = re.compile(r"^(\s*\d{1,2}[a-z]?\.)(\d)\2 ")
DIVISION = re.compile(r"^\s*(?:Chương [IVXL]+|Mục \d+)\s*$")
END = re.compile(r"^\s*(?:TM\. CHÍNH PHỦ|VĂN PHÒNG QUỐC HỘI|CHỦ TỊCH QUỐC HỘI|Luật này được Quốc hội|\(Xem tiếp theo)")


def fetch(path: str, digest: str) -> Path:
    url = path if path.startswith("https://") else CDN + path
    dest = PDFS / f"{digest[:16]}.pdf"
    # Kiểm cả bản đã tải: file bị sửa hay hỏng thì tải lại, để nguon.json luôn đúng với nội dung đã dùng.
    if not dest.exists() or hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
        PDFS.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if (got := hashlib.sha256(data).hexdigest()) != digest:
            raise SystemExit(f"SHA-256 không khớp: {url}\n  cần {digest}\n  nhận {got}")
        dest.write_bytes(data)
    return dest


def pdf_lines(pdf: Path) -> list[str]:
    """Các dòng nội dung, bỏ đầu trang và chú thích cuối trang, dồn lề từng trang về 0."""
    text = subprocess.run([shutil.which("pdftotext") or "pdftotext", "-enc", "UTF-8", "-layout", str(pdf), "-"],
                          capture_output=True, check=True).stdout.decode("utf-8")
    out: list[str] = []
    for page in text.split("\f"):
        lines = [x.rstrip() for x in page.splitlines() if x.strip() and not PAGE_HEADER.search(x)]
        for i, line in enumerate(lines):
            if FOOTNOTE.search(line):
                lines = lines[:i]
                break
        margin = min((len(x) - len(x.lstrip()) for x in lines), default=0)
        out += [MARKER.sub(r"\1 ", x[margin:]) for x in lines]
    return out


def split_articles(lines: list[str]) -> tuple[dict[int, tuple[str, list[str]]], list[str]]:
    """({số điều: (tên, các dòng)}, các dòng sau phần chữ ký)."""
    articles: dict[int, tuple[str, list[str]]] = {}
    number, body, in_title, in_division = 0, [], False, False
    for i, line in enumerate(lines):
        if number and END.match(line):
            if "Xem tiếp" in line:
                continue
            return articles, lines[i:]
        # Chỉ nhận điều kế tiếp, nên điều được trích trong câu không bị hiểu nhầm là điều mới.
        if (m := ARTICLE.match(line)) and int(m[1]) == number + 1:
            number, body, in_title, in_division = number + 1, [], True, False
            articles[number] = (m[2].strip(), body)
        elif DIVISION.match(line):
            in_division = True
        elif in_division or not number:
            continue
        elif in_title and not line.startswith(" ") and not ITEM.match(line):
            title, _ = articles[number]
            articles[number] = (f"{title} {line.strip()}", body)
        else:
            in_title = False
            body.append(line)
    return articles, []


def paragraphs(lines: list[str]) -> list[str]:
    """Nối các dòng bị ngắt: đoạn mới bắt đầu bằng số khoản, chữ điểm, hoặc dòng thụt lề viết hoa."""
    out: list[str] = []
    for line in lines:
        text = " ".join(line.split())
        starts = ITEM.match(text) or (line.startswith("  ") and text[0].isupper()
                                      and (not out or out[-1][-1] in ".:;”"))
        if starts or not out:
            out.append(text)
        else:
            out[-1] += " " + text
    return out


def linear_formulas(lines: list[str], formulas: list[str]) -> list[str]:
    """Thay khối công thức nhiều cột (từ sau dòng "...sau:" tới "Trong đó" hoặc khoản kế) bằng một dòng.

    Công thức thứ n thuộc về khoản n. Câu mở đầu của điều cũng kết thúc bằng "công thức sau:" nên không tính.
    """
    out: list[str] = []
    placed, clause, skipping = 0, 0, False
    for line in lines:
        text = line.strip()
        if skipping and (text.startswith("Trong đó") or ITEM.match(text)):
            skipping = False
        if skipping:
            continue
        if m := re.match(r"(\d{1,2})\. ", text):
            clause = int(m[1])
        if " x " in text:
            raise SystemExit(f"còn sót công thức nhiều cột ở khoản {clause}: {text}")
        out.append(line)
        if placed < len(formulas) and clause == placed + 1 and re.search(r"(công thức sau|được tính như sau):$", text):
            out.append("    " + formulas[placed])
            placed += 1
            skipping = True
    if placed != len(formulas):
        raise SystemExit(f"còn {len(formulas) - placed} công thức chưa đặt được chỗ")
    return out


def retirement_table(lines: list[str]) -> list[str]:
    """Bảng tuổi nghỉ hưu hai nửa nam, nữ -> mỗi giới một câu liệt kê theo năm."""
    head = next((i for i, x in enumerate(lines) if "Lao động nam" in x and "Lao động nữ" in x), None)
    if head is None:
        return lines
    tail = next(i for i in range(head, len(lines)) if "Việc đối chiếu" in lines[i])
    text = " ".join(" ".join(lines[head:tail]).split())
    ages = {"nam": {}, "nữ": {}}
    for year, age in re.findall(r"(Từ năm \d{4} trở đi|\b20\d\d)\s+(\d\d tuổi(?: \d tháng)?)", text):
        ages["nam" if year not in ages["nam"] and len(ages["nam"]) == len(ages["nữ"]) and len(ages["nam"]) < 8
             else "nữ"][year] = age
    if (len(ages["nam"]), len(ages["nữ"])) != (8, 15):
        raise SystemExit(f"bảng tuổi nghỉ hưu đọc sai: {ages}")
    rows = [f"    Lao động {sex}: " + "; ".join(
        f"{y[0].lower() + y[1:] if y[0] == 'T' else 'năm ' + y} là {a}" for y, a in ages[sex].items()) + "."
        for sex in ages]
    return [*lines[:head], *rows, *lines[tail:]]


def wage_table(lines: list[str]) -> list[str]:
    head = next((i for i, x in enumerate(lines) if re.match(r"\s*Vùng\s+Mức lương", x)), None)
    if head is None:
        return lines
    tail = next(i for i in range(head, len(lines)) if lines[i].strip().startswith("2. "))
    rows = re.findall(r"Vùng (I{1,3}|IV)\s+([\d.]+)\s+([\d.]+)", " ".join(lines[head:tail]))
    if [r[0] for r in rows] != ["I", "II", "III", "IV"]:
        raise SystemExit(f"bảng lương tối thiểu đọc sai: {rows}")
    return [*lines[:head], *(f"- Vùng {z}: {month} đồng một tháng, {hour} đồng một giờ." for z, month, hour in rows),
            *lines[tail:]]


def regions(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Phụ lục địa bàn: mỗi tỉnh, thành phố là một mục."""
    out: list[tuple[str, list[str]]] = []
    for line in lines:
        if m := re.match(r"^\s*(\d+)\. ((?:Tỉnh|Thành phố) .+)$", line):
            if int(m[1]) != len(out) + 1:
                raise SystemExit(f"phụ lục địa bàn thiếu mục trước: {line}")
            out.append((f"Vùng lương tối thiểu tại {m[2][0].lower() + m[2][1:].strip()}", []))
        elif out:
            out[-1][1].append(line)
    return [(title, paragraphs(body)) for title, body in out]


def expand(ranges: dict[str, str]) -> dict[int, str]:
    out = {}
    for key, why in ranges.items():
        first, _, last = key.partition("-")
        out |= dict.fromkeys(range(int(first), int(last or first) + 1), why)
    return out


def build(source: Source) -> str:
    lines = [x for path, digest in source.pdfs for x in pdf_lines(fetch(path, digest))]
    articles, rest = split_articles(lines)
    if len(articles) != source.articles:
        raise SystemExit(f"{source.name}: tách được {len(articles)} điều, cần {source.articles}")
    sections: list[tuple[str, list[str]]] = []
    skip = expand(source.skip)
    for number, (title, body) in articles.items():
        if number in skip:
            continue
        body = wage_table(retirement_table(body))
        if number in source.formulas:
            body = linear_formulas(body, source.formulas[number])
        text = "\n".join(paragraphs(body))
        for target, old, new, basis in source.amend:
            if target != number:
                continue
            if old is None:  # thay trọn điểm a của khoản 1
                old = re.search(r"^a\) .+$", text, re.M)[0]
            if text.count(old) != 1:
                raise SystemExit(f"{source.name} Điều {number}: không áp được sửa đổi theo {basis}")
            text = text.replace(old, new)
        sections.append((f"Điều {number}. {title}", text.split("\n")))
    if source.name == "nghi_dinh_399_2026":
        found = regions(rest)
        if len(found) != 34:
            raise SystemExit(f"phụ lục địa bàn có {len(found)} tỉnh, cần 34")
        sections += found
    return f"# {source.title}\n" + "".join(f"\n## {t}\n\n" + "\n".join(p) + "\n" for t, p in sections)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    listing = []
    for s in SOURCES:
        text = build(s)
        (OUT / f"{s.name}.md").write_text(text, encoding="utf-8", newline="\n")
        print(f"{s.name}.md: {text.count(chr(10) + '## ')} mục, {len(text.split())} từ")
        listing.append({
            "file": f"{s.name}.md", "so_hieu": s.number, "hieu_luc_tu": s.effective, "ghi_chu": s.note,
            "bo_qua": {f"Điều {k}": v for k, v in s.skip.items()},
            "sua_doi": [f"Điều {n}: {basis}" for n, _, _, basis in s.amend],
            "nguon": [{"url": p if p.startswith("https://") else CDN + p, "sha256": d} for p, d in s.pdfs]})
    (OUT / "nguon.json").write_text(json.dumps({"ra_soat_hieu_luc": CHECKED, "van_ban": listing}, ensure_ascii=False,
                                               indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
