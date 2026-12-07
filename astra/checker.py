"""양식 규칙 검사와 문체 점검.

운영 서비스는 한컴오피스로 실제 PDF를 렌더링해 쪽마다 판정한다. 이 저장소에는 한컴 엔진이
없으므로 Renderer 인터페이스를 두고, 기본값으로 글자 수 기반 추정 렌더러를 쓴다.
"""
from __future__ import annotations

import re

from .models import CallSpec, ReviewNote, Section

# 제안서에서 'AI가 쓴 티'로 자주 지적되는 표현 (공감 인터뷰·사용자 테스트에서 모은 예)
STYLE_PATTERNS = [
    (r"획기적", "근거 없는 과장 표현"),
    (r"극대화", "근거 없는 과장 표현"),
    (r"시너지", "추상적 표현"),
    (r"다양한\s*\S+\s*(을|를)\s*통해", "구체성이 없는 표현"),
    (r"것으로\s*기대(된다|됩니다)", "기대 효과는 수치로 쓰기"),
    (r"매우\s*중요", "평가자가 판단할 표현"),
    (r"(했다|이다)\.", "제안서 문체(~합니다/개조식)와 다른 서술형 종결"),
]


class EstimateRenderer:
    """글자 크기로 한 쪽에 들어가는 글자 수를 어림해 쪽수를 추정한다."""

    def chars_per_page(self, font_pt: float | None) -> int:
        pt = font_pt or 11.0
        return int(1800 * (11.0 / pt) ** 2)

    def pages(self, sections: list[Section], font_pt: float | None, chapter_break: bool) -> int:
        cpp = self.chars_per_page(font_pt)
        if chapter_break:
            return sum(max(1, -(-len(s.text) // cpp)) for s in sections)
        return max(1, -(-sum(len(s.text) for s in sections) // cpp))


def check_format(call: CallSpec, sections: list[Section], renderer: EstimateRenderer | None = None) -> list[ReviewNote]:
    renderer = renderer or EstimateRenderer()
    notes = []
    for s in sections:
        limit = call.rules.max_chars_per_field.get(s.field_key)
        if limit and len(s.text) > limit:
            notes.append(ReviewNote("format", s.criterion_id, f"글자 수 {len(s.text)}자 > 제한 {limit}자"))
    if call.rules.max_pages:
        pages = renderer.pages(sections, call.rules.font_size_pt, call.rules.chapter_page_break)
        if pages > call.rules.max_pages:
            longest = max(sections, key=lambda s: len(s.text))
            notes.append(ReviewNote("format", longest.criterion_id, f"추정 {pages}쪽 > 제한 {call.rules.max_pages}쪽: 가장 긴 섹션부터 줄이기"))
    return notes


def check_style(sections: list[Section]) -> list[ReviewNote]:
    notes = []
    for s in sections:
        for i, sent in enumerate(s.sentences):
            for pat, why in STYLE_PATTERNS:
                if re.search(pat, sent):
                    notes.append(ReviewNote("style", s.criterion_id, f"{i + 1}번째 문장 '{re.search(pat, sent).group(0)}': {why}"))
    return notes


def style_ratio(sections: list[Section]) -> float:
    """점검 표현이 들어간 문장 비율 (TIPS 성능지표 'AI 문체 문장 비율')."""
    total = sum(len(s.sentences) for s in sections)
    hit = sum(1 for s in sections for sent in s.sentences if any(re.search(p, sent) for p, _ in STYLE_PATTERNS))
    return round(hit / total, 3) if total else 0.0
