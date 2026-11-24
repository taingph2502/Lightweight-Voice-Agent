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


def test_clause_number_stays_with_its_text():
    clause = " ".join(["từ"] * 150)
    parts = split_document("a.md", f"## Điều 1. Nghỉ\n1. {clause}.\n2. {clause}.\n3a. {clause}.")
    assert [p.text[:5] for p in parts] == ["1. từ", "2. từ", "3a. t"]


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
