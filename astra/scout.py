"""SCOUT: 공고에서 평가 항목·배점·서식 규칙을 뽑는다.

입력은 공고 본문 텍스트(마크다운·일반 텍스트) 또는 URL이다. 표 형식
"| 항목 | 배점 | 세부 기준 | 양식 칸 |"과 목록 형식 "1. 항목 (20점)"을 모두 읽는다.
"""
from __future__ import annotations

import html
import re
import urllib.request

from .models import CallSpec, Criterion, FormatRule

ROW_RE = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+(?:\.\d+)?)\s*(?:점)?\s*\|\s*([^|]*?)\s*\|(?:\s*([^|]*?)\s*\|)?\s*$")
LIST_RE = re.compile(r"^\s*(?:\d+[.)]|[-*])\s*(.+?)\s*[(（]\s*(\d+(?:\.\d+)?)\s*점\s*[)）]\s*(?:[:：-]\s*(.*))?$")


def load_text(src: str) -> str:
    if src.startswith(("http://", "https://")):
        with urllib.request.urlopen(src, timeout=60) as r:
            raw = r.read().decode("utf-8", "replace")
        raw = re.sub(r"<(script|style).*?</\1>", " ", raw, flags=re.S)
        return html.unescape(re.sub(r"<[^>]+>", "\n", raw))
    with open(src, encoding="utf-8") as f:
        return f.read()


def _slug(title: str, i: int) -> str:
    return f"c{i + 1}"


def parse_call(text: str) -> CallSpec:
    lines = text.splitlines()
    title = next((l.lstrip("# ").strip() for l in lines if l.strip()), "공고")
    criteria: list[Criterion] = []
    for line in lines:
        m = ROW_RE.match(line)
        if m and not set(m.group(1)) <= set("-: "):
            name, pts, detail, key = m.group(1), float(m.group(2)), m.group(3), (m.group(4) or "").strip()
            criteria.append(Criterion(id="", title=name, points=pts, detail=detail, field_key=key))
            continue
        m = LIST_RE.match(line)
        if m:
            criteria.append(Criterion(id="", title=m.group(1), points=float(m.group(2)), detail=m.group(3) or ""))
    for i, c in enumerate(criteria):
        c.id = _slug(c.title, i)
        c.field_key = c.field_key or c.id
    return CallSpec(title=title, criteria=criteria, rules=parse_rules(text, criteria))


def parse_rules(text: str, criteria: list[Criterion]) -> FormatRule:
    rule = FormatRule()
    m = re.search(r"(\d+)\s*(?:쪽|페이지|page)\s*(?:이내|이하)", text)
    if m:
        rule.max_pages = int(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:포인트|pt|point)", text, re.I)
    if m:
        rule.font_size_pt = float(m.group(1))
    if re.search(r"(새|다음)\s*(쪽|페이지)", text):
        rule.chapter_page_break = True
    by_title = {c.title: c.field_key for c in criteria}
    for m in re.finditer(r"([^\s\-*·,]+(?:\s[^\s\-*·,]+)?)\s*칸은\s*(\d+)\s*자\s*이내", text):
        name = m.group(1).strip()
        key = next((k for t, k in by_title.items() if name in t or t in name), name)
        rule.max_chars_per_field[key] = int(m.group(2))
    return rule


def scout(src: str) -> CallSpec:
    spec = parse_call(load_text(src))
    if not spec.criteria:
        raise ValueError("공고에서 평가 항목을 찾지 못했습니다. 표나 '항목 (20점)' 목록이 있는지 확인하세요.")
    return spec
