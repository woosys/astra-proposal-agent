"""python -m unittest discover -s tests"""
import json
import os
import tempfile
import unittest
import zipfile

from astra import hwpx
from astra.author import write_section
from astra.checker import check_format, check_style, style_ratio
from astra.llm import LLM, MockLLM, assert_cross_model, make_llm
from astra.mapper import build_mapping, coverage
from astra.models import Section
from astra.pipeline import run
from astra.scholar import from_json, from_page, tokens
from astra.scout import parse_call

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "examples")
CALL = os.path.join(EX, "call_sample.md")
PROFILE = os.path.join(EX, "profile_sample.json")


def load_call():
    with open(CALL, encoding="utf-8") as f:
        return parse_call(f.read())


def load_profile():
    with open(PROFILE, encoding="utf-8") as f:
        return from_json(json.load(f))


class ScoutTest(unittest.TestCase):
    def test_table_criteria_and_rules(self):
        call = load_call()
        self.assertEqual([c.points for c in call.criteria], [25, 30, 25, 20])
        self.assertEqual([c.field_key for c in call.criteria], ["goal", "method", "capacity", "impact"])
        self.assertEqual(call.rules.max_pages, 10)
        self.assertEqual(call.rules.font_size_pt, 11)
        self.assertTrue(call.rules.chapter_page_break)
        self.assertEqual(call.rules.max_chars_per_field, {"goal": 600})

    def test_list_format(self):
        call = parse_call("공고\n1. 연구 목표 (40점): 명확성\n2. 연구 역량 (60점)\n본문 5쪽 이내")
        self.assertEqual([(c.title, c.points) for c in call.criteria], [("연구 목표", 40), ("연구 역량", 60)])
        self.assertEqual(call.rules.max_pages, 5)


class ScholarMapperTest(unittest.TestCase):
    def test_page_parsing(self):
        prof = from_page("논문\n- 흉부 CT 폐결절 검출 모델 연구 (2024)\n- 짧음 (2020)\n소개 문단")
        self.assertEqual(len(prof.achievements), 1)
        self.assertEqual(prof.achievements[0].year, 2024)

    def test_tokens_strip_particles(self):
        self.assertIn("의료영상", tokens("의료영상을 활용한"))

    def test_mapping_links_evidence(self):
        rows = build_mapping(load_call(), load_profile())
        self.assertEqual(len(rows), 4)
        capacity = next(r for r in rows if r.criterion.field_key == "capacity")
        self.assertTrue(capacity.evidence)
        self.assertGreaterEqual(coverage(rows), 0.75)

    def test_unmatched_criterion_needs_more(self):
        call = parse_call("공고\n1. 해양 생태 복원 계획 (100점)")
        rows = build_mapping(call, load_profile())
        self.assertTrue(rows[0].needs_more)


class AuthorCheckerTest(unittest.TestCase):
    def test_section_keeps_only_known_evidence(self):
        call, rows = load_call(), build_mapping(load_call(), load_profile())

        class Liar(LLM):
            provider = "fake"

            def complete(self, system, prompt):
                return '{"sentences": [{"text": "근거 있음", "evidence": ["a1", "zz"]}]}'

        row = next(r for r in rows if any(a.id == "a1" for a in r.evidence))
        sec = write_section(Liar("x"), row, call)
        self.assertEqual(sec.evidence_ids, [["a1"]])

    def test_char_limit_and_style(self):
        call = load_call()
        long = Section("c1", "goal", ["가" * 700], [["a1"]])
        self.assertTrue(any("제한 600자" in n.message for n in check_format(call, [long])))
        hype = Section("c2", "method", ["획기적인 성능을 극대화했다."], [[]])
        self.assertGreaterEqual(len(check_style([hype])), 2)
        self.assertEqual(style_ratio([hype]), 1.0)


class HwpxTest(unittest.TestCase):
    def test_fill_keeps_structure_and_mimetype_first(self):
        with tempfile.TemporaryDirectory() as d:
            tpl, out = os.path.join(d, "t.hwpx"), os.path.join(d, "o.hwpx")
            hwpx.make_demo_template(tpl, [("목표", "goal"), ("방법", "method")])
            self.assertEqual(hwpx.placeholders(tpl), ["goal", "method"])
            missing = hwpx.fill(tpl, {"goal": "A&B <목표>"}, out)
            self.assertEqual(missing, ["method"])
            with zipfile.ZipFile(out) as z:
                first = z.infolist()[0]
                self.assertEqual(first.filename, "mimetype")
                self.assertEqual(first.compress_type, zipfile.ZIP_STORED)
                xml = z.read("Contents/section0.xml").decode()
            self.assertIn("A&amp;B &lt;목표&gt;", xml)
            self.assertIn("{{method}}", xml)


class PipelineTest(unittest.TestCase):
    def test_same_model_rejected(self):
        with self.assertRaises(ValueError):
            assert_cross_model(make_llm("mock:a"), make_llm("mock:a"))

    def test_end_to_end_mock(self):
        with tempfile.TemporaryDirectory() as d:
            tpl = os.path.join(d, "t.hwpx")
            hwpx.make_demo_template(tpl, [("목표", "goal"), ("방법", "method"), ("역량", "capacity"), ("효과", "impact")])
            res = run(CALL, PROFILE, MockLLM("author"), MockLLM("reviewer"), d, template=tpl, log=lambda s: None)
            self.assertEqual(res["status"], "done")
            self.assertEqual(res["unfilled_fields"], [])
            for name in ("1_mapping.md", "2_draft.md", "3_review.md", "report.json", "4_proposal.hwpx"):
                self.assertTrue(os.path.exists(os.path.join(d, name)), name)
            self.assertIn("흉부 CT", hwpx.read_text(os.path.join(d, "4_proposal.hwpx")))

    def test_not_approved_stops(self):
        with tempfile.TemporaryDirectory() as d:
            res = run(CALL, PROFILE, MockLLM("author"), MockLLM("reviewer"), d, approve=lambda rows: False, log=lambda s: None)
            self.assertEqual(res["status"], "not_approved")
            self.assertFalse(os.path.exists(os.path.join(d, "2_draft.md")))


if __name__ == "__main__":
    unittest.main()
