"""파이프라인 단계끼리 주고받는 데이터 구조."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Criterion:
    """공고의 평가 항목 하나 (예: '연구 목표의 명확성', 20점)."""
    id: str
    title: str
    points: float
    detail: str = ""
    field_key: str = ""  # 양식 파일에서 이 항목의 본문이 들어갈 자리 ({{field_key}})


@dataclass
class FormatRule:
    """기관 양식의 서식 규칙. 값이 None이면 그 규칙은 공고에 없다는 뜻이다."""
    max_pages: int | None = None
    font_size_pt: float | None = None
    max_chars_per_field: dict[str, int] = field(default_factory=dict)
    chapter_page_break: bool = False


@dataclass
class CallSpec:
    """SCOUT가 공고에서 뽑아낸 것."""
    title: str
    criteria: list[Criterion]
    rules: FormatRule


@dataclass
class Achievement:
    """연구자의 실적 하나 (논문, 과제, 특허)."""
    id: str
    kind: str  # paper | project | patent
    title: str
    year: int
    keywords: list[str] = field(default_factory=list)


@dataclass
class Profile:
    """SCHOLAR가 정리한 연구자 프로필."""
    name: str
    affiliation: str
    fields: list[str]
    achievements: list[Achievement]


@dataclass
class MappingRow:
    """연결표 한 줄: 평가 항목 ↔ 근거 실적."""
    criterion: Criterion
    evidence: list[Achievement]
    score: float

    @property
    def needs_more(self) -> bool:
        return not self.evidence


@dataclass
class Section:
    """AUTHOR가 쓴 섹션. sentences와 evidence_ids는 같은 길이로 문장별 근거를 담는다."""
    criterion_id: str
    field_key: str
    sentences: list[str]
    evidence_ids: list[list[str]]

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


@dataclass
class ReviewNote:
    """REVIEWER나 검사기가 남긴 지적 하나."""
    view: str  # evidence | style | format | overall
    criterion_id: str
    message: str
    severity: str = "fix"  # fix | info


@dataclass
class Review:
    notes: list[ReviewNote]
    score: float  # 0~100, 평가 항목 배점으로 가중한 종합 점수

    def to_fix(self) -> set[str]:
        return {n.criterion_id for n in self.notes if n.severity == "fix"}
