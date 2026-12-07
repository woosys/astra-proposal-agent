"""명령줄 실행.

    python -m astra run --call examples/call_sample.md --profile examples/profile_sample.json \
        --template examples/template_demo.hwpx --out out/

    python -m astra demo-template examples/template_demo.hwpx
"""
from __future__ import annotations

import argparse
import os
import sys

from . import hwpx
from .llm import make_llm
from .mapper import to_markdown
from .pipeline import run


def _interactive_approve(rows) -> bool:
    print(to_markdown(rows))
    return input("이 연결표로 작성할까요? [y/N] ").strip().lower() == "y"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="astra", description="연구자 맞춤형 과제 제안서 작성 (TEAM 아스트라 수업 구현)")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="공고와 연구자 프로필로 제안서 초안을 만든다")
    r.add_argument("--call", required=True, help="공고 파일(.md/.txt) 또는 URL")
    r.add_argument("--profile", required=True, help="연구자 프로필 JSON 또는 소개 페이지 URL")
    r.add_argument("--template", help="{{필드}}가 들어간 HWPX 양식")
    r.add_argument("--out", default="out")
    r.add_argument("--author", default=os.environ.get("ASTRA_AUTHOR", "mock:author"),
                   help="작성 모델 (예: anthropic:claude-sonnet-5-5)")
    r.add_argument("--reviewer", default=os.environ.get("ASTRA_REVIEWER", "mock:reviewer"),
                   help="심사 모델, 작성 모델과 달라야 함 (예: openai:<model>)")
    r.add_argument("--rounds", type=int, default=3)
    r.add_argument("--ask", action="store_true", help="작성 전에 연결표 승인을 묻는다")

    t = sub.add_parser("demo-template", help="시연용 단순 HWPX 패키지를 만든다")
    t.add_argument("path")

    a = p.parse_args(argv)
    if a.cmd == "demo-template":
        hwpx.make_demo_template(a.path, [
            ("1. 연구 목표", "goal"), ("2. 연구 내용 및 방법", "method"), ("3. 연구 역량", "capacity"),
            ("4. 활용 계획 및 기대효과", "impact")])
        print(f"만듦: {a.path} 자리: {hwpx.placeholders(a.path)}")
        return 0
    res = run(a.call, a.profile, make_llm(a.author), make_llm(a.reviewer), a.out, template=a.template,
              max_rounds=a.rounds, approve=_interactive_approve if a.ask else (lambda rows: True))
    print(f"끝: {res}")
    return 0 if res.get("status") == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
