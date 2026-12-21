"""Tiện ích xử lý chuỗi tiếng Việt."""
from __future__ import annotations

import re
import unicodedata


def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s: str) -> str:
    """Chữ thường, bỏ dấu, bỏ dấu câu, gộp khoảng trắng."""
    s = strip_accents(s.lower())
    s = re.sub(r"[^\w\s.,]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fmt_num(x: float) -> str:
    """2150.4 -> '2.150' (kiểu Việt Nam)."""
    return f"{x:,.0f}".replace(",", ".")
