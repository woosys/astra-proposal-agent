"""SCHOLAR: 연구자 실적을 모아 정규화한다.

입력은 프로필 JSON 파일이거나 연구자 소개 페이지 URL이다. 소개 페이지에서는
"제목 (2024)" 꼴의 줄을 실적으로 읽는다. 연구자가 결과를 확인하고 고치는 것을 전제로 한다.
"""
from __future__ import annotations

import json
import re

from .models import Achievement, Profile
from .scout import load_text

YEAR_RE = re.compile(r"(.{6,160}?)[\s,(（]*((?:19|20)\d{2})[)）]?")
STOP = {"및", "의", "을", "를", "이", "가", "에", "에서", "위한", "기반", "연구", "개발", "통한", "대한", "and", "of", "the", "for", "a", "in", "with", "on"}


def tokens(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]+|[가-힣]{2,}", text.lower())
    out = []
    for w in words:
        w = re.sub(r"(을|를|이|가|은|는|의|에|와|과|로|으로)$", "", w) if re.match(r"[가-힣]", w) else w
        if len(w) >= 2 and w not in STOP:
            out.append(w)
    return out


def _kind(title: str) -> str:
    t = title.lower()
    if "특허" in t or "patent" in t:
        return "patent"
    if "과제" in t or "사업" in t or "project" in t:
        return "project"
    return "paper"


def from_json(data: dict) -> Profile:
    ach = []
    for i, a in enumerate(data.get("achievements", [])):
        ach.append(Achievement(id=a.get("id") or f"a{i + 1}", kind=a.get("kind") or _kind(a["title"]),
                               title=a["title"], year=int(a.get("year", 0)),
                               keywords=a.get("keywords") or tokens(a["title"])))
    return Profile(name=data["name"], affiliation=data.get("affiliation", ""),
                   fields=data.get("fields", []), achievements=ach)


def from_page(text: str, name: str = "", affiliation: str = "") -> Profile:
    ach = []
    seen = set()
    for line in text.splitlines():
        m = YEAR_RE.search(line.strip())
        if not m:
            continue
        title = m.group(1).strip(" -*·,.")
        if len(title) < 6 or title in seen:
            continue
        seen.add(title)
        ach.append(Achievement(id=f"a{len(ach) + 1}", kind=_kind(title), title=title,
                               year=int(m.group(2)), keywords=tokens(title)))
    return Profile(name=name, affiliation=affiliation, fields=[], achievements=ach)


def scholar(src: str, name: str = "", affiliation: str = "") -> Profile:
    if src.endswith(".json"):
        with open(src, encoding="utf-8") as f:
            return from_json(json.load(f))
    return from_page(load_text(src), name=name, affiliation=affiliation)
