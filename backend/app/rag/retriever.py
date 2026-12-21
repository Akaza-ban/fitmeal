"""HybridRetriever: kết hợp tìm từ khóa (BM25) và tìm vector.

Điểm hợp nhất = α·BM25 chuẩn hóa + (1−α)·cosine chuẩn hóa (min–max trên tập ứng viên), α = 0,5.

Vì sao lai: điểm cosine của mô hình nhúng tiếng Việt dồn sát nhau (câu lạc đề vẫn ~0,82), nên một mình
vector không phân biệt được "có thông tin" hay "không". Kết quả chỉ được coi là LIÊN QUAN khi khớp
ít nhất một từ khóa có nghĩa (BM25 > 0) hoặc có cosine rất cao.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from app.core.text import norm
from app.rag.documents import RagDoc, fingerprint
from app.rag.embedder import Embedder
from app.rag.store import VectorStore

ALPHA = 0.5  # trọng số BM25 trong điểm hợp nhất
# Từ không mang nghĩa tìm kiếm (đã bỏ dấu). Cụm 2 từ chỉ bị bỏ khi CẢ HAI từ đều nằm trong danh sách.
STOPWORDS = set("""
a ai an anh ba bai bao bi bua cac cach can cha chi cho chu co con cua cung da dang day de den deu di do dong duoc
em gi gio giup gom ha hay hem hoac hoi hom hon khi khong ko la lai lam len luc ma minh mon mot muon nao nay ne nen
nhe nhieu nhu nhung nhat no noi oi phai phan qua ra roi sao se tai tap the theo thi thu tot toi tren trong tu va
vay ve vi voi xin
""".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", norm(text))
    uni = [w for w in words if w not in STOPWORDS]
    bi = [f"{a}_{b}" for a, b in zip(words, words[1:]) if not (a in STOPWORDS and b in STOPWORDS)]
    return uni + bi


@dataclass
class Hit:
    id: str
    kind: str
    title: str
    text: str
    score: float  # điểm hợp nhất 0–1
    bm25: float
    cosine: float | None


class HybridRetriever:
    def __init__(self, docs: list[RagDoc], embedder: Embedder, store: VectorStore):
        self.docs = docs
        self.by_id = {d.id: d for d in docs}
        self.embedder = embedder
        self.store = store
        self.bm25 = BM25Okapi([tokens(f"{d.title} {d.text}") for d in docs])
        self.fingerprint = fingerprint(docs, embedder.name)
        self.title_tokens = [set(tokens(d.title)) for d in docs]

    def mentions_title(self, query: str) -> bool:
        """Câu hỏi nhắc tới tên một món / bài: khớp một cụm 2 từ, hoặc ≥ 2 từ của cùng một tên."""
        q = set(tokens(query))
        for tt in self.title_tokens:
            common = q & tt
            if any("_" in w for w in common) or len(common) >= 2 or (len(tt) == 1 and common):
                return True
        return False

    # ---------------------------------------------------------------- nạp
    def ensure_index(self, force: bool = False) -> bool:
        """Nhúng và ghi vào kho nếu kho trống hoặc dữ liệu / mô hình đã đổi. Trả True nếu vừa nạp lại."""
        if not force and self.store.fingerprint() == self.fingerprint and self.store.count() == len(self.docs):
            return False
        vecs = self.embedder.embed_documents([d.text for d in self.docs])
        self.store.rebuild(self.docs, vecs, self.fingerprint)
        return True

    # ---------------------------------------------------------------- tìm
    def search(self, query: str, k: int = 5, kind: str | None = None, allowed_ids: set[str] | None = None,
               excluded_ids: set[str] | None = None) -> list[Hit]:
        pool = [d.id for d in self.docs
                if (kind is None or d.kind == kind)
                and (allowed_ids is None or d.id in allowed_ids)
                and not (excluded_ids and d.id in excluded_ids)]
        if not pool:
            return []
        pool_set = set(pool)
        q_tokens = tokens(query)
        bm = self.bm25.get_scores(q_tokens) if q_tokens else np.zeros(len(self.docs))
        bm_by_id = {d.id: max(0.0, float(x)) for d, x in zip(self.docs, bm)}
        dense = self.store.query(self.embedder.embed_query(query), k=len(pool), ids=pool)
        cos_by_id = {i: c for i, c in dense if i in pool_set}

        def minmax(vals: dict[str, float]) -> dict[str, float]:
            if not vals:
                return {}
            lo, hi = min(vals.values()), max(vals.values())
            return {i: (v - lo) / (hi - lo) if hi > lo else (1.0 if hi > 0 else 0.0) for i, v in vals.items()}

        bm_n = minmax({i: bm_by_id[i] for i in pool})
        cos_n = minmax(cos_by_id)
        fused = {i: ALPHA * bm_n.get(i, 0.0) + (1 - ALPHA) * cos_n.get(i, 0.0) for i in pool}
        hits = []
        for i, sc in sorted(fused.items(), key=lambda x: -x[1]):
            cos = cos_by_id.get(i)
            relevant = bm_by_id[i] > 0 or (cos is not None and cos >= self.embedder.dense_only_min)
            if not relevant:
                continue
            d = self.by_id[i]
            hits.append(Hit(id=i, kind=d.kind, title=d.title, text=d.text, score=round(sc, 4),
                            bm25=round(bm_by_id[i], 3), cosine=None if cos is None else round(cos, 4)))
            if len(hits) >= k:
                break
        return hits
