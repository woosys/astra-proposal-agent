"""언어모델 연결.

작성(AUTHOR)과 심사(REVIEWER)는 서로 다른 모델을 쓴다. 같은 모델이 자기 글을 채점하면
점수가 부풀려지기 때문이다 (docs/architecture.md 참고).

- mock: API 키 없이 돌아가는 결정적 모델. 시연·테스트용.
- anthropic:<model>, openai:<model>: 실제 API. 키는 환경변수 ANTHROPIC_API_KEY, OPENAI_API_KEY.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

PAYLOAD_RE = re.compile(r"<<PAYLOAD>>(.*?)<<END>>", re.S)
TASK_RE = re.compile(r"<<TASK:(\w+)>>")


class LLM:
    provider = "base"

    def __init__(self, model: str):
        self.model = model

    @property
    def name(self) -> str:
        return f"{self.provider}:{self.model}"

    def complete(self, system: str, prompt: str) -> str:  # pragma: no cover - 인터페이스
        raise NotImplementedError


class MockLLM(LLM):
    """프롬프트에 실린 구조화 데이터로 결정적인 답을 만든다. 네트워크를 쓰지 않는다."""
    provider = "mock"

    def complete(self, system: str, prompt: str) -> str:
        task = TASK_RE.search(prompt)
        payload = json.loads(PAYLOAD_RE.search(prompt).group(1)) if PAYLOAD_RE.search(prompt) else {}
        if task and task.group(1) == "author":
            return json.dumps(self._author(payload), ensure_ascii=False)
        if task and task.group(1) == "review":
            return json.dumps(self._review(payload), ensure_ascii=False)
        return "{}"

    @staticmethod
    def _author(p: dict) -> dict:
        crit = p["criterion"]
        ev = p["evidence"]
        fix = p.get("fix_notes", [])
        sents = []
        if ev:
            lead = ev[0]
            sents.append({"text": f"본 연구팀은 {lead['title']}({lead['year']})에서 확보한 결과를 바탕으로 '{crit['title']}' 요구에 대응합니다.",
                          "evidence": [lead["id"]]})
            for e in ev[1:3]:
                sents.append({"text": f"{e['title']}({e['year']})의 성과는 이 항목의 실현 가능성을 뒷받침합니다.", "evidence": [e["id"]]})
        else:
            sents.append({"text": f"'{crit['title']}' 항목은 연구자 실적에서 직접 근거를 찾지 못해 연구자 확인이 필요합니다. [보완 필요]",
                          "evidence": []})
        if crit.get("detail"):
            sents.append({"text": f"평가 기준({crit['detail']})에 맞춰 목표와 측정 방법을 구체적으로 제시합니다.",
                          "evidence": [e["id"] for e in ev[:1]]})
        if fix:
            # 지적받은 표현은 다시 쓰지 않는다
            sents = [s for s in sents if "획기적" not in s["text"]]
        return {"sentences": sents}

    @staticmethod
    def _review(p: dict) -> dict:
        notes = []
        total, got = 0.0, 0.0
        for sec in p["sections"]:
            pts = sec["points"]
            total += pts
            missing = [s for s, ev in zip(sec["sentences"], sec["evidence_ids"]) if not ev]
            if missing:
                notes.append({"view": "evidence", "criterion_id": sec["criterion_id"],
                              "message": f"근거 없는 문장 {len(missing)}개: 실적을 붙이거나 연구자 확인 필요", "severity": "fix"})
            ratio = 1 - len(missing) / max(1, len(sec["sentences"]))
            got += pts * (0.6 + 0.4 * ratio)
        score = round(100 * got / total, 1) if total else 0.0
        notes.append({"view": "overall", "criterion_id": "*", "message": f"평가 항목 가중 점수 {score}", "severity": "info"})
        return {"notes": notes, "score": score}


class AnthropicLLM(LLM):
    provider = "anthropic"

    def complete(self, system: str, prompt: str) -> str:
        body = {"model": self.model, "max_tokens": 4000, "system": system,
                "messages": [{"role": "user", "content": prompt}]}
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
            headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                     "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.load(r)
        return "".join(b.get("text", "") for b in data["content"])


class OpenAILLM(LLM):
    provider = "openai"

    def complete(self, system: str, prompt: str) -> str:
        body = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                   {"role": "user", "content": prompt}]}
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.load(r)
        return data["choices"][0]["message"]["content"]


PROVIDERS = {"mock": MockLLM, "anthropic": AnthropicLLM, "openai": OpenAILLM}


def make_llm(spec: str) -> LLM:
    """'provider:model' 문자열로 모델을 만든다. 예: 'anthropic:claude-sonnet-5-5', 'mock:author'."""
    provider, _, model = spec.partition(":")
    if provider not in PROVIDERS:
        raise ValueError(f"알 수 없는 provider: {provider}")
    return PROVIDERS[provider](model or "default")


def assert_cross_model(author: LLM, reviewer: LLM) -> None:
    """작성과 심사에 같은 모델을 쓰지 못하게 막는다."""
    if author.name == reviewer.name:
        raise ValueError(f"작성과 심사가 같은 모델입니다: {author.name}. 심사는 다른 모델로 지정하세요.")


def parse_json(text: str) -> dict:
    """모델 답에서 JSON 객체 하나를 꺼낸다 (코드 블록으로 감싸 온 경우 포함)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("모델 답에서 JSON을 찾지 못했습니다")
    return json.loads(m.group(0))
