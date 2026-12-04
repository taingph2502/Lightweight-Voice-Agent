"""Chất lượng tìm tài liệu với model bge-m3 thật, chỉ cần CPU. Chạy cả trên CI để chặn thay đổi làm tìm kiếm kém đi.

Dùng bộ 15 tài liệu mẫu nhỏ trong tests/tai_lieu_mau, không phải bộ quy định lao động mà trợ lý đang dùng.
"""

import json

import pytest

from agent.config import ROOT, load_config
from agent.rag import Embedder, Rag

CFG = load_config().rag
SAMPLES = ROOT / "tests/tai_lieu_mau"
CASES = json.loads((ROOT / "tests/cau_hoi_tai_lieu.json").read_text(encoding="utf-8"))["cau_hoi"]
# Hiện chặn được 3/5 câu không có đáp án; hai câu còn lại vượt ngưỡng điểm. Cải thiện được thì nâng số này lên.
MIN_REFUSED = 3

pytestmark = pytest.mark.skipif(not (CFG.model_dir / "model.onnx").exists(), reason="chưa tải model bge-m3")


@pytest.fixture(scope="module")
def embedder():
    return Embedder(CFG.model_dir)


@pytest.fixture(scope="module")
def rag(embedder):
    return Rag(SAMPLES, embedder, CFG.cache, CFG.top_k, CFG.min_score)


def test_best_passage_is_from_the_right_file(rag):
    wrong = []
    for case in CASES:
        if case["file"]:
            hits = rag.search(case["hoi"])
            if not hits or hits[0][1].file != case["file"]:
                wrong.append(case["hoi"])
    assert wrong == []


def test_unanswerable_questions_are_refused(rag):
    unanswerable = [c["hoi"] for c in CASES if not c["file"]]
    leaked = [q for q in unanswerable if rag.search(q)]
    assert len(unanswerable) - len(leaked) >= MIN_REFUSED, f"lọt qua ngưỡng: {leaked}"


def test_follow_up_uses_previous_question(rag):
    hits = rag.search("Thế còn tầng ba?", "Máy in ở tầng hai bảo hành đến khi nào?")
    assert hits[0][1].file == "van_phong/may_in.md"


def test_changing_folder_changes_domain(embedder):
    library = Rag(SAMPLES / "thu_vien", embedder, CFG.cache, CFG.top_k, CFG.min_score)
    assert {p.file for p in library.passages} == {
        "gio_mo_cua.md", "muon_tra_sach.md", "the_ban_doc.md", "phong_tu_hoc.md", "may_tinh.md"}
