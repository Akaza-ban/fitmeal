"""GroundingChecker: mọi con số kèm đơn vị trong câu trả lời phải có trong kết quả công cụ."""
from __future__ import annotations

import re
from typing import Any, Iterable

NUM_UNIT = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d+)?)\s*(kcal|calo(?:rie)?s?|cal\b|gram\b|gam\b|g\b|%)",
    re.IGNORECASE,
)
ANY_NUM = re.compile(r"\d{1,3}(?:\.\d{3})+|\d+(?:[.,]\d+)?")


def parse_vn_number(s: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        return float(s.replace(".", ""))
    return float(s.replace(",", "."))


def collect_numbers(obj: Any, out: set[float] | None = None) -> set[float]:
    """Lấy mọi số trong dữ liệu (dict/list/chuỗi) của kết quả công cụ."""
    out = set() if out is None else out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        for m in ANY_NUM.findall(obj):
            try:
                out.add(parse_vn_number(m))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, out)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            collect_numbers(v, out)
    return out


class GroundingChecker:
    def __init__(self, tolerance: float = 1.0):
        self.tol = tolerance

    def numbers_in(self, text: str) -> list[tuple[str, float]]:
        res = []
        for m in NUM_UNIT.finditer(text):
            try:
                res.append((m.group(0).strip(), parse_vn_number(m.group(1))))
            except ValueError:
                pass
        return res

    def check(self, answer: str, allowed: Iterable[float]) -> list[str]:
        allowed = list(allowed)
        bad = []
        for raw, val in self.numbers_in(answer):
            if not any(abs(val - a) <= max(self.tol, abs(a) * 0.005) for a in allowed):
                bad.append(raw)
        return bad

    @staticmethod
    def strip_sentences(answer: str, bad: list[str]) -> str:
        """Bỏ các câu chứa số không kiểm chứng được; giữ nguyên xuống dòng và nhãn in đậm đầu dòng (**Với bạn:**)."""
        out = []
        for line in answer.split("\n"):
            if not line.strip():
                out.append("")
                continue
            m = re.match(r"\s*(\*\*[^*]+\*\*)\s*", line)
            label, body = (m.group(1), line[m.end():]) if m else ("", line)
            keep = " ".join(x for x in re.split(r"(?<=[.!?])\s+", body) if x and not any(b in x for b in bad)).strip()
            if keep:  # dòng chỉ còn nhãn mà nội dung bị loại hết thì bỏ cả dòng
                out.append(f"{label} {keep}".strip())
        text = "\n".join(out)
        return re.sub(r"\n{3,}", "\n\n", text).strip()
