"""Làm sạch văn bản LLM và tách câu theo luồng để đưa sang TTS."""

import re

_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_LINE_PREFIX = re.compile(r"^\s*(?:#{1,6}\s+|>\s*|[-*+•]\s+)", re.MULTILINE)
_EMPHASIS = re.compile(r"(?<!\w)([*_]{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)")

# Dấu kết câu, có thể kèm ngoặc đóng, và phải có khoảng trắng theo sau. Nhờ vậy ".env", "3.12" không bị cắt.
_END = re.compile(r"[.!?…]+[\"'”’)\]`*]*(?=\s)|\n")
# Danh xưng viết tắt không bao giờ kết câu.
_TITLE = re.compile(r"(?:^|\s)(?:TP|Tp|ThS|TS|PGS|GS|BS|KS|Mr|Mrs|Ms|Dr|vd|VD)\.$")
# "v.v." có thể kết câu; chỉ cắt khi chữ kế tiếp viết hoa.
_ETC = re.compile(r"v\.v\.+$", re.IGNORECASE)
_LIST_NUMBER = re.compile(r"^\s*\d{1,2}\.$")

FIRST_MAX = 60  # câu đầu dài hơn mức này thì cắt ở dấu phẩy để có tiếng sớm
FIRST_MIN = 20


def clean(text: str) -> str:
    """Bỏ markdown, giữ nguyên nội dung."""
    text = _LINK.sub(r"\1", text)
    text = _LINE_PREFIX.sub("", text)
    text = text.replace("`", "").replace("**", "")
    text = _EMPHASIS.sub(r"\2", text)
    return " ".join(text.split())


def speakable(text: str) -> bool:
    return any(c.isalnum() for c in text)


class SentenceSplitter:
    """Nhận từng mẩu chữ, trả các câu đã trọn và đã làm sạch."""

    def __init__(self) -> None:
        self._buf = ""
        self._first = True

    def feed(self, piece: str) -> list[str]:
        self._buf += piece
        out: list[str] = []
        while (cut := self._find_cut()) is not None:
            self._emit(self._buf[:cut], out)
            self._buf = self._buf[cut:].lstrip()
        return out

    def flush(self) -> list[str]:
        out: list[str] = []
        self._emit(self._buf, out)
        self._buf = ""
        return out

    def _emit(self, raw: str, out: list[str]) -> None:
        sentence = clean(raw)
        if speakable(sentence):
            out.append(sentence)
            self._first = False

    def _find_cut(self) -> int | None:
        for m in _END.finditer(self._buf):
            head = self._buf[: m.end()]
            if m.group() != "\n":
                if _TITLE.search(head) or _LIST_NUMBER.match(head):
                    continue
                if _ETC.search(head):
                    rest = self._buf[m.end() :].lstrip()
                    if not rest:
                        return None  # chưa thấy chữ kế tiếp, chờ thêm
                    if not rest[0].isupper():
                        continue
            return m.end()
        if self._first and len(self._buf) > FIRST_MAX:
            commas = [m.end() for m in re.finditer(r",(?=\s)", self._buf) if m.end() >= FIRST_MIN]
            if commas:
                return commas[0]
        return None
