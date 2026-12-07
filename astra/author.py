"""AUTHOR: 연결표를 바탕으로 평가 항목별 섹션을 쓴다.

모델에게는 항목, 근거 실적, 서식 제한, 이전 지적을 구조화해서 주고, 문장마다 근거 실적 ID를
붙인 JSON으로 받는다. 근거가 없는 문장은 빈 목록으로 남겨 심사 단계에서 잡히게 한다.
"""
from __future__ import annotations

import json

from .llm import LLM, parse_json
from .models import CallSpec, MappingRow, ReviewNote, Section

SYSTEM = (
    "너는 정부 R&D 과제 제안서를 쓰는 작성자다. 연구자의 실제 실적에 근거한 문장만 쓴다. "
    "과장·상투 표현(획기적, 극대화, 시너지 등)을 쓰지 않는다. 문장마다 근거 실적 ID를 붙인다. "
    '답은 {"sentences": [{"text": "...", "evidence": ["a1"]}]} 형식의 JSON 하나로만 한다.'
)


def _payload(row: MappingRow, call: CallSpec, fix_notes: list[ReviewNote]) -> dict:
    c = row.criterion
    return {
        "criterion": {"id": c.id, "title": c.title, "points": c.points, "detail": c.detail},
        "evidence": [{"id": a.id, "title": a.title, "year": a.year, "kind": a.kind} for a in row.evidence],
        "max_chars": call.rules.max_chars_per_field.get(c.field_key),
        "fix_notes": [n.message for n in fix_notes],
    }


def write_section(llm: LLM, row: MappingRow, call: CallSpec, fix_notes: list[ReviewNote] | None = None) -> Section:
    fix_notes = fix_notes or []
    prompt = (f"<<TASK:author>>\n공고: {call.title}\n아래 평가 항목의 섹션을 써라. 이전 지적이 있으면 반영하라.\n"
              f"<<PAYLOAD>>{json.dumps(_payload(row, call, fix_notes), ensure_ascii=False)}<<END>>")
    data = parse_json(llm.complete(SYSTEM, prompt))
    valid = {a.id for a in row.evidence}
    sents, evs = [], []
    for s in data.get("sentences", []):
        text = str(s.get("text", "")).strip()
        if not text:
            continue
        sents.append(text)
        evs.append([e for e in s.get("evidence", []) if e in valid])  # 연결표에 없는 근거는 버린다
    limit = call.rules.max_chars_per_field.get(row.criterion.field_key)
    if limit:
        while len(" ".join(sents)) > limit and len(sents) > 1:
            sents.pop(); evs.pop()
    return Section(criterion_id=row.criterion.id, field_key=row.criterion.field_key, sentences=sents, evidence_ids=evs)
