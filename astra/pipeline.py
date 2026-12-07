"""4단계 흐름: 조사(SCOUT·SCHOLAR 병렬) → 연결·승인 → 작성(AUTHOR) → 이종 모델 심사(REVIEWER).

심사에서 'fix' 지적을 받은 섹션만 다시 쓰고, 지적이 없거나 반복 상한에 이르면 끝낸다.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from typing import Callable

from . import hwpx
from .author import write_section
from .checker import style_ratio
from .llm import LLM, assert_cross_model
from .mapper import build_mapping, coverage, to_markdown
from .models import CallSpec, MappingRow, Profile, Review, Section
from .reviewer import review
from .scholar import scholar
from .scout import scout

Approve = Callable[[list[MappingRow]], bool]


def auto_approve(rows: list[MappingRow]) -> bool:
    return True


def run(call_src: str, profile_src: str, author: LLM, reviewer: LLM, out_dir: str,
        template: str | None = None, max_rounds: int = 3, approve: Approve = auto_approve,
        log: Callable[[str], None] = print) -> dict:
    assert_cross_model(author, reviewer)
    os.makedirs(out_dir, exist_ok=True)

    # 1. 조사: 공고와 연구자를 동시에
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_call, f_prof = ex.submit(scout, call_src), ex.submit(scholar, profile_src)
        call: CallSpec = f_call.result()
        prof: Profile = f_prof.result()
    log(f"[조사] 평가 항목 {len(call.criteria)}개, 실적 {len(prof.achievements)}개")

    # 2. 연결표와 연구자 승인
    rows = build_mapping(call, prof)
    _write(out_dir, "1_mapping.md", f"# 평가 항목–실적 연결표\n\n{to_markdown(rows)}\n")
    log(f"[연결] 근거 연결률 {coverage(rows):.0%}")
    if not approve(rows):
        log("[승인] 연구자가 연결표를 승인하지 않아 멈춥니다. 1_mapping.md를 고친 뒤 다시 실행하세요.")
        return {"status": "not_approved"}

    # 3. 작성 → 4. 심사 → 지적받은 섹션만 다시 쓰기
    by_id = {r.criterion.id: r for r in rows}
    sections = {r.criterion.id: write_section(author, r, call) for r in rows}
    history = []
    rv: Review | None = None
    for rnd in range(1, max_rounds + 1):
        rv = review(reviewer, call, list(sections.values()))
        fix = rv.to_fix()
        history.append({"round": rnd, "score": rv.score, "fix": sorted(fix),
                        "notes": [asdict(n) for n in rv.notes]})
        log(f"[심사 {rnd}] 점수 {rv.score}, 다시 쓸 항목 {sorted(fix) or '없음'}")
        rewritable = [cid for cid in fix if cid in by_id and by_id[cid].evidence]
        if not rewritable or rnd == max_rounds:
            break
        for cid in rewritable:
            notes = [n for n in rv.notes if n.criterion_id == cid]
            sections[cid] = write_section(author, by_id[cid], call, notes)

    secs = list(sections.values())
    _write(out_dir, "2_draft.md", _draft_md(call, secs))
    _write(out_dir, "3_review.md", _review_md(history))
    result = {
        "status": "done", "call": call.title, "author": author.name, "reviewer": reviewer.name,
        "rounds": len(history), "final_score": rv.score if rv else None,
        "evidence_coverage": coverage(rows), "style_ratio": style_ratio(secs),
        "needs_more": [r.criterion.title for r in rows if r.needs_more],
    }
    if template:
        out_hwpx = os.path.join(out_dir, "4_proposal.hwpx")
        missing = hwpx.fill(template, {s.field_key: s.text for s in secs}, out_hwpx)
        result["hwpx"] = out_hwpx
        result["unfilled_fields"] = missing
        log(f"[출력] {out_hwpx} (채우지 못한 칸: {missing or '없음'})")
    _write(out_dir, "report.json", json.dumps(result, ensure_ascii=False, indent=2))
    return result


def _write(d: str, name: str, text: str) -> None:
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(text)


def _draft_md(call: CallSpec, secs: list[Section]) -> str:
    titles = {c.id: (c.title, c.points) for c in call.criteria}
    out = [f"# {call.title} — 제안서 초안\n"]
    for s in secs:
        t, p = titles[s.criterion_id]
        out.append(f"## {t} ({p:g}점)\n")
        for sent, ev in zip(s.sentences, s.evidence_ids):
            out.append(f"- {sent}  `근거: {', '.join(ev) if ev else '없음'}`")
        out.append("")
    return "\n".join(out)


def _review_md(history: list[dict]) -> str:
    out = ["# 심사 기록\n"]
    for h in history:
        out.append(f"## {h['round']}차 · 점수 {h['score']}\n")
        for n in h["notes"]:
            out.append(f"- [{n['view']}] {n['criterion_id']}: {n['message']} ({n['severity']})")
        out.append("")
    return "\n".join(out)
