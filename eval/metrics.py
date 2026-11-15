"""Chấm điểm: WER, tỷ lệ đúng thuật ngữ, khoảng tin cậy bootstrap theo câu."""

from collections.abc import Sequence
from functools import cache

import numpy as np
from vnasr.text import normalize_text

ROUNDS = 2000


@cache
def words(text: str) -> tuple[str, ...]:
    return tuple(normalize_text(text).split())


def edit_distance(ref: Sequence[str], hyp: Sequence[str]) -> int:
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        diagonal, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            diagonal, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diagonal + (r != h))
    return row[-1]


def contains(hyp: Sequence[str], term: Sequence[str]) -> bool:
    n = len(term)
    return n > 0 and any(tuple(hyp[i : i + n]) == tuple(term) for i in range(len(hyp) - n + 1))


def spoken_terms(text: str, terms: Sequence[str]) -> list[str]:
    """Chỉ giữ thuật ngữ thật sự có trong câu chuẩn; vài nhãn viết khác câu ("prolin" và "proline")."""
    return [t for t in terms if contains(words(text), words(t))]


def wer_counts(refs: Sequence[str], hyps: Sequence[str]) -> np.ndarray:
    """Mảng [số lỗi, số từ] của từng câu."""
    return np.array([(edit_distance(words(r), words(h)), len(words(r))) for r, h in zip(refs, hyps, strict=True)])


def term_counts(terms: Sequence[Sequence[str]], hyps: Sequence[str]) -> np.ndarray:
    """Mảng [số thuật ngữ đúng, số thuật ngữ] của từng câu."""
    return np.array([(sum(contains(words(h), words(t)) for t in ts), len(ts))
                     for ts, h in zip(terms, hyps, strict=True)])


def ratio(counts: np.ndarray) -> float:
    return float(100 * counts[:, 0].sum() / counts[:, 1].sum())


def _resample(counts: np.ndarray) -> np.ndarray:
    picks = np.random.default_rng(0).integers(0, len(counts), (ROUNDS, len(counts)))
    sums = counts[picks].sum(axis=1)
    return 100 * sums[:, 0] / np.maximum(sums[:, 1], 1)


def summary(counts: np.ndarray) -> dict:
    """Tỷ lệ % kèm CI 95%, lấy mẫu lại theo câu."""
    low, high = np.percentile(_resample(counts), [2.5, 97.5])
    return {"value": ratio(counts), "low": float(low), "high": float(high), "n": int(counts[:, 1].sum())}


def difference(a: np.ndarray, b: np.ndarray) -> dict:
    """a − b tính bằng điểm %, trên cùng các câu (cùng hạt giống nên hai bên lấy cùng một mẫu)."""
    low, high = np.percentile(_resample(a) - _resample(b), [2.5, 97.5])
    return {"value": ratio(a) - ratio(b), "low": float(low), "high": float(high)}
