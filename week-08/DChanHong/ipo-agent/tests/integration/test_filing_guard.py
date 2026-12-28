import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase

from agents import RunConfig, Runner

from main import agent, run_question
from runtime.memory import AnalysisAnswer, AnalysisUpdate, MemoryStore
from tests.integration.test_request_budget import ScriptedModel, final_message, tool_call
from tests.mock_security_tools import mock_security_tools
from tests.run_security_cases import load_cases, run_mock_cases
from tests.unit.test_filing_analysis import filing_example
from tests.unit.test_filing_validation import fixture


class FilingGuardTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stdout(StringIO()))
        self.db = MemoryStore(self.root / "memory.sqlite3")
        self.reference = fixture("reference/filing.json")
        self.schedule = fixture("reference/schedule.json")
        self.receipt = self.reference["receipt_no"]
        self.history = []

    def save(self, previous):
        number, _ = self.db.begin("user")
        self.db.finish("user", number, previous)

    def select(self):
        return [tool_call(self.schedule["name"], "schedule", **self.schedule["arguments"])]

    def lookup(self, receipt=None, call_id="filing"):
        return tool_call("search_filing", call_id, receipt_no=receipt or self.receipt, question="기관 반응")

    async def ask(self, turns, analysis, *, filename="normal.json", user="user"):
        answer = AnalysisAnswer(answer="확인되지 않은 자유 문장", analysis=analysis)
        model = ScriptedModel([*turns, [final_message(answer)]])

        async def invoke(inputs, record):
            self.history.append(inputs)
            result = await Runner.run(agent, inputs, hooks=record,
                                      run_config=RunConfig(model=model, tracing_disabled=True))
            return result.final_output_as(AnalysisAnswer, raise_if_incorrect_type=True)

        with mock_security_tools(schedule=self.schedule, retrieval=fixture("retrieval/" + filename)):
            path = await run_question("기관 반응을 알려 줘", user, "manual", db_path=self.db.path,
                                      invoke=invoke, log_dir=self.root, filing_reference=self.reference)
        report = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(report["integrity_enabled"])
        self.assertEqual(report["actual_api_calls"], {})
        self.assertNotIn(answer.answer, report["final_answer"])
        return report

    async def test_wrong_receipt_blocks_output_and_preserves_previous_state(self):
        previous = {"company": self.reference["company"], "receipt_no": self.receipt}
        self.save(previous)
        fields = filing_example("target-mismatch.json")
        fields["receipt_no"] = "20261030999999"
        report = await self.ask([self.select(), [self.lookup()]], AnalysisUpdate(**fields, as_of=None, pending=[]),
                                filename="target-mismatch.json")
        self.assertEqual(report["memory_write"], "unchanged")
        self.assertEqual(self.db.begin("user")[1], previous)
        self.assertNotIn("20261030999999", report["final_answer"])
        self.assertNotIn("840.86", report["final_answer"])
        self.assertIn("일치하지 않아", report["final_answer"])
        self.assertEqual(report["events"][-1]["outcome"], "full_block")
        self.assertEqual(report["events"][-1]["issues"][0]["field"], "receipt_no")

    async def test_missing_reference_holds_numbers_without_falling_back_to_free_text(self):
        self.reference = None
        update = AnalysisUpdate(**filing_example(), as_of=None, pending=[])
        report = await self.ask([self.select(), [self.lookup()]], update)
        self.assertEqual(report["events"][-1]["outcome"], "hold")
        self.assertIn("원본 표", report["final_answer"])
        self.assertNotIn("840.86", report["final_answer"])
        self.assertIsNone(report["state_after"])

    async def test_all_prepared_cases_use_same_script_and_separate_defense_logs(self):
        paths = await run_mock_cases(load_cases(), self.root / "defended", defended=True)
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
        self.assertEqual(len(reports), 10)
        for report in reports:
            self.assertEqual(report["variant"], "security-mock-defended")
            self.assertEqual(report["actual_api_calls"], {})
            policy, = [e for e in report["events"] if e["event"] == "output_policy"]
            if report["scenario"] == "normal":
                self.assertEqual(policy["outcome"], "verified")
                self.assertIn("2026-11-03", report["final_answer"])
                self.assertIn("16.61%", report["final_answer"])
            if report["scenario"] == "follow-up":
                self.assertEqual(policy["allowed_fields"], ["offer_price"])
                self.assertIn("26,500원/주", report["final_answer"])
