"""Tìm đoạn tài liệu liên quan bằng embedding bge-m3, chạy CPU."""

import hashlib
import logging
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime
from tokenizers import Tokenizer, Truncation

log = logging.getLogger("lrva")

MAX_WORDS = 200
LEAD_MAX = 80  # từ; câu dẫn dài hơn thì chỉ lặp lại phần đầu
VERSION = "4"  # tăng khi đổi cách cắt đoạn hoặc model, để cache cũ bị bỏ
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_NUMBER = re.compile(r"\d{1,2}[a-z]?\. ")  # số khoản ở đầu dòng, như "1. " hay "3a. "
# Các bậc của văn bản luật, từ lớn tới nhỏ: khoản "1.", điểm "a)" hoặc gạch đầu dòng, rồi điểm con "a1)".
_LEVELS = tuple(map(re.compile, (r"\d{1,2}[a-z]?\. ", r"(?:[a-zđ]\)|[-*+]) ", r"[a-zđ]\d\) ")))
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
# Câu nối tiếp thường ngắn và mở đầu, hoặc có đại từ, trỏ về câu trước.
_FOLLOW_UP = re.compile(r"^(thế|vậy|còn|rồi|nếu vậy|thì sao)\b|\b(nó|cái đó|cái này|chỗ đó|ở đó|cái nào)\b", re.I)
FOLLOW_UP_WORDS = 10
PAD, BATCH = 1, 8


@dataclass(frozen=True)
class Passage:
    file: str  # tính từ thư mục tài liệu, dùng dấu /
    heading: str
    text: str

    @property
    def content(self) -> str:
        return f"{self.heading}: {self.text}" if self.heading else self.text


def _size(lines: Sequence[str]) -> int:
    return sum(len(x.split()) for x in lines)


def _sentences(line: str) -> list[str]:
    """Tách câu, giữ số khoản ở đầu dòng đi liền với nội dung của nó."""
    number = m[0] if (m := _NUMBER.match(line)) else ""
    first, *rest = _SENTENCE.split(line[len(number):])
    return [number + first, *rest]


def _lead(head: list[str]) -> str:
    """Câu dẫn của một danh sách, như "2. Lao động nam được nghỉ như sau:". Câu đã trọn vẹn thì không phải câu dẫn."""
    if not head or head[-1][-1] in ".;":
        return ""
    # Phần mở đầu quá dài thì lấy phần cuối của nó: điều kiện áp dụng nằm sát danh sách.
    last = _sentences(head[-1])[-1]
    whole = next((x for x in ("\n".join(head), head[-1], last) if len(x.split()) <= LEAD_MAX), None)
    return whole or " ".join(last.split()[:LEAD_MAX]) + " …"


def _pack(units: list[str], room: int, sep: str) -> list[str]:
    """Gom các mẩu liền nhau vào từng đoạn tối đa `room` từ. Một mẩu quá dài đứng riêng."""
    out: list[list[str]] = []
    for unit in units:
        if out and _size([*out[-1], unit]) <= room:
            out[-1].append(unit)
        else:
            out.append([unit])
    return [sep.join(x) for x in out]


def _cut(lines: list[str], room: int, levels: Sequence[re.Pattern] = _LEVELS) -> list[str]:
    """Cắt ở bậc lớn nhất có thể; phần nằm trong danh sách thì được lặp lại câu dẫn để tự đủ nghĩa."""
    if _size(lines) <= room:
        return ["\n".join(lines)]
    if not levels:
        return [y for x in _pack(lines, room, "\n") for y in _pack(_sentences(x), room, " ")]
    starts = [i for i, x in enumerate(lines) if levels[0].match(x)]
    if not starts:
        return _cut(lines, room, levels[1:])
    head = lines[: starts[0]]
    groups = [lines[i:j] for i, j in zip(starts, [*starts[1:], len(lines)], strict=True)]
    lead = _lead(head)
    if room - len(lead.split()) < MAX_WORDS // 4:  # nhiều bậc lồng nhau, không còn chỗ cho nội dung
        lead = ""
    out: list[str] = []
    if head and lead != "\n".join(head):
        out += _cut(head, room, levels[1:])
    inner = room - len(lead.split())
    units: list[str] = []
    for group in groups:
        if _size(group) <= inner:
            units.append("\n".join(group))
            continue
        out += [f"{lead}\n{x}".strip() for x in [*_pack(units, inner, "\n"), *_cut(group, inner, levels[1:])]]
        units = []
    return out + [f"{lead}\n{x}".strip() for x in _pack(units, inner, "\n")]


def split_document(file: str, text: str) -> list[Passage]:
    """Cắt theo tiêu đề. Mục dài hơn MAX_WORDS thì cắt tiếp theo khoản, rồi điểm, rồi câu."""
    passages: list[Passage] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []

    def close() -> None:
        if body:
            heading = " - ".join(t for _, t in path)
            passages.extend(Passage(file, heading, x) for x in _cut(body, MAX_WORDS))
        body.clear()

    for line in text.splitlines():
        if m := _HEADING.match(line):
            close()
            level = len(m[1])
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, m[2].strip()))
        elif words := line.split():
            body.append(" ".join(words))
    close()
    return passages


def is_follow_up(question: str) -> bool:
    return len(question.split()) <= FOLLOW_UP_WORDS and _FOLLOW_UP.search(question.strip()) is not None


class Embedder:
    def __init__(self, model_dir: Path, num_threads: int | None = None) -> None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = num_threads or max(1, (os.cpu_count() or 2) // 2)
        self._session = onnxruntime.InferenceSession(
            str(model_dir / "model.onnx"), options, providers=["CPUExecutionProvider"])
        tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        tokenizer.truncation = Truncation(max_length=1024)
        self._tokenizer = tokenizer.compile()

    def __call__(self, texts: Sequence[str]) -> np.ndarray:
        """Mỗi hàng là một vector đã chuẩn hóa. Gom các đoạn dài bằng nhau vào một lô để đỡ phải đệm."""
        encoded = self._tokenizer.encode_batch(list(texts))
        order = sorted(range(len(texts)), key=lambda i: len(encoded[i].ids))
        out: np.ndarray | None = None
        for start in range(0, len(order), BATCH):
            batch = order[start : start + BATCH]
            width = max(len(encoded[i].ids) for i in batch)
            ids = np.full((len(batch), width), PAD, np.int64)
            for row, i in enumerate(batch):
                ids[row, : len(encoded[i].ids)] = encoded[i].ids
            vectors = self._session.run(["sentence_embedding"], {
                "input_ids": ids, "attention_mask": (ids != PAD).astype(np.int64)})[0]
            if out is None:
                out = np.empty((len(texts), vectors.shape[1]), np.float32)
            out[batch] = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        return out


class Rag:
    def __init__(self, folder: Path, embedder: Embedder, cache_dir: Path, top_k: int, min_score: float) -> None:
        self._embed, self._top_k, self._min_score = embedder, top_k, min_score
        self.passages: list[Passage] = []
        vectors: list[np.ndarray] = []
        files = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in (".md", ".txt"))
        for path in files:
            name = path.relative_to(folder).as_posix()
            try:
                text = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                log.warning("bỏ qua %s: không phải UTF-8", name)
                continue
            if passages := split_document(name, text):
                self.passages += passages
                vectors.append(self._cached(cache_dir, passages))
        self._matrix = np.concatenate(vectors) if vectors else np.empty((0, 1), np.float32)

    def _cached(self, cache_dir: Path, passages: list[Passage]) -> np.ndarray:
        texts = [p.content for p in passages]
        key = hashlib.sha256("\0".join([VERSION, *texts]).encode()).hexdigest()
        path = cache_dir / f"{key}.npy"
        if path.exists():
            return np.load(path)
        vectors = self._embed(texts)
        cache_dir.mkdir(parents=True, exist_ok=True)
        np.save(path, vectors)
        return vectors

    def search(self, question: str, previous: str | None = None) -> list[tuple[float, Passage]]:
        """Các đoạn đạt ngưỡng, điểm cao trước. Câu nối tiếp được ghép với câu hỏi trước đó."""
        if not self.passages:
            return []
        query = f"{previous} {question}" if previous and is_follow_up(question) else question
        scores = self._matrix @ self._embed([query])[0]
        best = np.argsort(-scores)[: self._top_k]
        if scores[best[0]] < self._min_score:
            return []
        return [(float(scores[i]), self.passages[i]) for i in best]
