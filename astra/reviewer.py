"""REVIEWER: 작성 모델과 다른 모델이 평가 항목 기준으로 심사한다.

심사는 근거 → 문체 → 양식 → 종합의 네 관점으로 나눈다. 문체·양식은 규칙 검사기 결과를
함께 붙이고, 근거와 종합 점수는 심사 모델이 매긴다.
"""
from __future__ import annotations

import json

from .checker import check_format, check_style
from .llm import LLM, parse_json
from .models import CallSpec, Review, ReviewNote, Section

SYSTEM = (
    "너는 정부 R&D 과제 선정 평가위원이다. 평가 항목과 배점 기준으로 제안서를 심사한다. "
    "근거 실적이 없는 문장, 평가 기준과 맞지 않는 내용을 지적한다. 점수는 0~100으로 매긴다. "
    '답은 {"notes": [{"view": "evidence|overall", "criterion_id": "c1", "message": "...", "severity": "fix|info"}], "score": 0} '
    "형식의 JSON 하나로만 한다."
)


def review(llm: LLM, call: CallSpec, sections: list[Section]) -> Review:
    points = {c.id: c.points for c in call.criteria}
    titles = {c.id: c.title for c in call.criteria}
    payload = {"sections": [{"criterion_id": s.criterion_id, "title": titles.get(s.criterion_id, ""),
                             "points": points.get(s.criterion_id, 0), "sentences": s.sentences,
                             "evidence_ids": s.evidence_ids} for s in sections]}
    prompt = (f"<<TASK:review>>\n공고: {call.title}\n아래 섹션들을 심사하라.\n"
              f"<<PAYLOAD>>{json.dumps(payload, ensure_ascii=False)}<<END>>")
    data = parse_json(llm.complete(SYSTEM, prompt))
    notes = [ReviewNote(n.get("view", "overall"), n.get("criterion_id", "*"), n.get("message", ""), n.get("severity", "fix"))
             for n in data.get("notes", [])]
    notes += check_style(sections) + check_format(call, sections)
    return Review(notes=notes, score=float(data.get("score", 0)))
