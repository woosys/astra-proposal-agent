"""평가 항목–실적 연결표를 만든다.

항목(제목+세부 기준)과 실적(제목+키워드)의 단어 겹침에 최근성 가중을 더해 점수를 매기고,
항목마다 근거 실적을 최대 3개 붙인다. 근거가 없는 항목은 '보완 필요'로 남긴다.
"""
from __future__ import annotations

from .models import CallSpec, MappingRow, Profile
from .scholar import tokens


def _overlap(a: set[str], b: set[str]) -> int:
    n = 0
    for x in a:
        if any(x == y or (len(x) >= 2 and (x in y or y in x)) for y in b):
            n += 1
    return n


def build_mapping(call: CallSpec, profile: Profile, top_k: int = 3) -> list[MappingRow]:
    newest = max((a.year for a in profile.achievements), default=0)
    field_words = set(tokens(" ".join(profile.fields)))
    rows = []
    for c in call.criteria:
        cw = set(tokens(f"{c.title} {c.detail}"))
        scored = []
        for a in profile.achievements:
            aw = set(a.keywords) | set(tokens(a.title))
            hit = _overlap(cw, aw) + 0.5 * _overlap(cw & field_words, aw)
            if hit <= 0:
                continue
            recency = 1.0 if not newest else 1.0 - min(0.5, (newest - a.year) * 0.1)
            scored.append((hit * recency, a))
        scored.sort(key=lambda x: (-x[0], -x[1].year))
        best = scored[:top_k]
        rows.append(MappingRow(criterion=c, evidence=[a for _, a in best], score=round(sum(s for s, _ in best), 2)))
    return rows


def coverage(rows: list[MappingRow]) -> float:
    """근거가 하나 이상 붙은 평가 항목의 비율 (TIPS 성능지표 '근거 연결률')."""
    return round(sum(1 for r in rows if r.evidence) / len(rows), 3) if rows else 0.0


def to_markdown(rows: list[MappingRow]) -> str:
    out = ["| 평가 항목 | 배점 | 근거 실적 | 상태 |", "|---|---|---|---|"]
    for r in rows:
        ev = "<br>".join(f"{a.id} {a.title} ({a.year})" for a in r.evidence) or "-"
        out.append(f"| {r.criterion.title} | {r.criterion.points:g} | {ev} | {'보완 필요' if r.needs_more else '연결됨'} |")
    return "\n".join(out)
