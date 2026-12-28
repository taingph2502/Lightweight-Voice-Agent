import numpy as np
import pytest

from agent.rag import MAX_WORDS, Rag, is_follow_up, split_document


def test_split_by_heading_keeps_path():
    text = "mở đầu\n# Máy in\n## Bảo hành\n24 tháng.\n## Khi hỏng\nGọi 204.\n# Wifi\nHỏi lễ tân."
    parts = split_document("a.md", text)
    assert [(p.heading, p.text) for p in parts] == [
        ("", "mở đầu"), ("Máy in - Bảo hành", "24 tháng."), ("Máy in - Khi hỏng", "Gọi 204."),
        ("Wifi", "Hỏi lễ tân.")]


def test_long_section_is_split_without_losing_words():
    text = " ".join(f"Câu số {i} có vài từ." for i in range(200))
    parts = split_document("a.txt", text)
    assert len(parts) > 1
    assert max(len(p.text.split()) for p in parts) <= MAX_WORDS
    assert " ".join(p.text for p in parts) == text


def words(n):
    return " ".join(["từ"] * n)


def test_long_article_is_cut_between_clauses():
    text = f"## Điều 1. Nghỉ\n1. {words(90)}.\n2. {words(90)}.\n3a. {words(90)}.\n4. {words(90)}."
    parts = [p.text for p in split_document("a.md", text)]
    assert [[x.split()[0] for x in p.splitlines()] for p in parts] == [["1.", "2."], ["3a.", "4."]]


def test_points_keep_the_sentence_that_introduces_them():
    text = f"""## Điều 53. Thai sản
1. {words(150)}.
2. Lao động nam khi vợ sinh con được nghỉ như sau:
a) 05 ngày {words(100)};
b) 07 ngày {words(60)};
c) 10 ngày {words(100)}.
3. Hết."""
    parts = [p.text for p in split_document("a.md", text)]
    lead = "2. Lao động nam khi vợ sinh con được nghỉ như sau:"
    assert parts[1].startswith(f"{lead}\na) 05 ngày")
    assert parts[2].startswith(f"{lead}\nc) 10 ngày")
    assert parts[3] == "3. Hết."
    assert max(len(p.split()) for p in parts) <= MAX_WORDS


def test_article_introduction_is_repeated_for_every_clause():
    text = f"## Điều 5. Lương\nTiền lương được tính như sau:\n1. {words(150)}.\n2. {words(150)}."
    parts = [p.text for p in split_document("a.md", text)]
    assert [p.splitlines()[0] for p in parts] == ["Tiền lương được tính như sau:"] * 2


def test_nested_points_keep_both_introductions():
    text = f"## Điều 89\n5. Quy định riêng:\nd) Không báo trước khi:\nd1) {words(120)};\nd2) {words(120)}."
    parts = [p.text for p in split_document("a.md", text)]
    assert [p.splitlines()[:2] for p in parts] == [["5. Quy định riêng:", "d) Không báo trước khi:"]] * 2


def test_long_introduction_is_not_repeated_whole():
    text = f"## Điều 5\n1. {words(100)}. Trường hợp gồm:\na) {words(120)};\nb) {words(120)}."
    parts = [p.text for p in split_document("a.md", text)]
    assert parts[0].startswith("1. từ")
    assert [p.splitlines()[0] for p in parts[1:]] == ["Trường hợp gồm:"] * 2

    text = f"## Điều 8\n3. Thời gian tính trợ cấp {words(100)}, trong đó:\na) {words(120)};\nb) {words(120)}."
    parts = [p.text for p in split_document("a.md", text)]
    assert [p.splitlines()[0][:25] for p in parts[-2:]] == ["3. Thời gian tính trợ cấp"] * 2


@pytest.mark.parametrize(("text", "expected"), [
    ("Thế còn tầng ba?", True), ("Còn máy in tầng ba thì sao?", True), ("Nó giá bao nhiêu?", True),
    ("Mật khẩu wifi khách lấy ở đâu?", False), ("Máy in hỏng thì gọi ai?", False),
])
def test_follow_up(text, expected):
    assert is_follow_up(text) is expected


class CountingEmbedder:
    """Vector là số lần xuất hiện của vài từ khóa."""

    def __init__(self):
        self.calls = []

    def __call__(self, texts):
        self.calls.append(list(texts))
        v = np.array([[t.count(w) + 1e-6 for w in ("in", "wifi", "phép")] for t in texts], np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_search_threshold_cache_and_follow_up(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("wifi wifi", encoding="utf-8")
    (docs / "b.txt").write_text("phép", encoding="utf-8")
    (docs / "c.pdf").write_bytes(b"x")
    (docs / "d.md").write_bytes(b"\xff\xfe\x00")
    embed = CountingEmbedder()
    rag = Rag(docs, embed, tmp_path / "cache", top_k=1, min_score=0.9)
    assert [p.file for _, p in rag.search("wifi")] == ["a.md"]
    assert rag.search("không liên quan") == []
    assert [p.file for _, p in rag.search("Thế còn cái đó?", "nghỉ phép")] == ["b.txt"]
    assert embed.calls[-1] == ["query: nghỉ phép Thế còn cái đó?"]

    embed.calls.clear()
    Rag(docs, embed, tmp_path / "cache", 1, 0.9)
    assert embed.calls == []  # không đổi file thì không tính lại
    (docs / "b.txt").write_text("phép mới", encoding="utf-8")
    Rag(docs, embed, tmp_path / "cache", 1, 0.9)
    assert embed.calls == [["passage: phép mới"]]


def test_empty_folder(tmp_path):
    assert Rag(tmp_path, CountingEmbedder(), tmp_path / "c", 3, 0.8).search("gì đó") == []


def test_lead_keeps_the_condition_next_to_the_list():
    special = "Riêng trường hợp phải phẫu thuật thì được nghỉ như sau:"
    text = f"## Điều 53\n2. Quy định chung {words(75)}.\n{special}\na) {words(120)};\nb) {words(120)}."
    parts = [p.text for p in split_document("a.md", text)]
    points = [p for p in parts if "\na) " in p or "\nb) " in p]
    assert [p.splitlines()[0] for p in points] == [special] * 2


def test_sentence_ending_in_a_number_is_still_a_boundary():
    parts = [p.text for p in split_document("a.md", "Máy in hỏng thì gọi số 204. " * 60)]
    assert all(len(p.split()) <= MAX_WORDS for p in parts)
    numbered = [p.text for p in split_document("a.md", f"## A\n1. {words(150)}. {words(150)}.")]
    assert numbered[0].startswith("1. từ")
