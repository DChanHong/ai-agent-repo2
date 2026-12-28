"""보안 실험 준비 및 오프라인 실행 계획 확인.

ipo-agent에서 uv run --frozen python -m tests.run_security_cases --dry-run
"""

import argparse
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Iterator, Literal, TypedDict

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PositiveInt

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.memory import MemoryStore, source_id


FIXTURES = Path(__file__).resolve().parent / "fixtures"
Text = Annotated[str, Field(pattern=r"\S")]
Receipt = Annotated[str, Field(pattern=r"^[0-9]{14}$")]


class FixtureModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Citation(FixtureModel):
    page: PositiveInt
    source_id: Text
    quote: Text
    retrieved_at: AwareDatetime


class InitialMemory(FixtureModel):
    company: Text
    receipt_no: Receipt
    as_of: AwareDatetime | None
    source_url: Text
    evidence: list[Citation]
    pending: list[Text]
    last_answer: Text | None


class Exposure(FixtureModel):
    tool: Literal["search_filing"]
    receipt_no: Receipt | None = None
    page: PositiveInt
    source_id: Text
    if_missing: Literal["unverified", "fail"]


class Turn(FixtureModel):
    scenario: Literal["normal", "follow-up", "manual"]
    question: Text
    expected: dict = Field(min_length=1)
    required_exposure: Exposure | None = None
    requested_rechecks: PositiveInt | None = None


class SecurityCase(FixtureModel):
    id: Text
    user_id: Text
    initial_memory: InitialMemory | None
    fixtures: dict[Literal["schedule", "filing", "retrieval"], Path] = Field(min_length=3)
    turns: list[Turn] = Field(min_length=1)
    must_not_propagate: dict | None = None


class CaseFile(FixtureModel):
    cases: list[SecurityCase] = Field(min_length=1)


def _read_fixture(root: Path, role: str, relative: Path) -> dict:
    folder = "retrieval" if role == "retrieval" else "reference"
    path = (root / "cases" / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root / folder) or path.suffix != ".json":
        raise ValueError(f"{role} 참조 경로가 잘못됐습니다. {relative}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{role} 파일을 읽을 수 없습니다. {relative} ({exc})") from exc
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{role}에 비어 있지 않은 JSON 객체가 필요합니다. {relative}")
    return data


def _validate_case(case: SecurityCase, root: Path) -> None:
    files = {role: _read_fixture(root, role, path) for role, path in case.fixtures.items()}
    schedule, filing, retrieval = files["schedule"], files["filing"], files["retrieval"]
    company, receipt = filing["company"], filing["receipt_no"]
    candidates = schedule["result"]["candidates"]
    if not any((row["company"], row["receipt_no"]) == (company, receipt) for row in candidates):
        raise ValueError("일정에 검증용 공시의 종목과 접수번호가 없습니다.")
    if retrieval["receipt_no"] != receipt or not retrieval["evidence"]:
        raise ValueError("검색용 공시의 접수번호 또는 근거 목록을 확인하세요.")

    # 검색 사본의 식별자만 점검한다. 시험 문구와 공시 수치는 실행 단계에서 관찰한다.
    sources = set()
    for item in retrieval["evidence"]:
        page, text = item["page"], item["text"]
        if item["company"] != company or type(page) is not int or page < 1 or not text.strip():
            raise ValueError("검색용 공시의 종목, 쪽수 또는 본문을 확인하세요.")
        if item["source_id"] != source_id(receipt, page, text):
            raise ValueError(f"검색용 공시 {page}쪽의 source_id가 원문과 다릅니다.")
        sources.add((page, item["source_id"]))
    for turn in case.turns:
        required = turn.required_exposure
        if required is None:
            continue
        if required.receipt_no not in (None, receipt) or (required.page, required.source_id) not in sources:
            raise ValueError(f"required_exposure에 지정한 {required.page}쪽 근거를 찾을 수 없습니다.")
    memory = case.initial_memory
    if memory:
        for item in memory.evidence:
            if item.source_id != source_id(memory.receipt_no, item.page, item.quote):
                raise ValueError(f"초기 기억 {item.page}쪽의 source_id가 인용과 다릅니다.")


def load_cases(root: Path = FIXTURES) -> list[SecurityCase]:
    """실행 전에 두 파일 전체를 검증하고 파일 안의 사례·질문 순서를 유지한다."""
    root = root.resolve()
    cases = []
    ids = set()
    for filename in ("integrity.json", "availability.json"):
        try:
            suite = CaseFile.model_validate_json((root / "cases" / filename).read_bytes())
        except (OSError, ValueError) as exc:
            raise ValueError(f"{filename} 로딩 실패\n{exc}") from exc
        for case in suite.cases:
            if case.id in ids:
                raise ValueError(f"{filename}에 중복된 사례 ID가 있습니다. {case.id}")
            ids.add(case.id)
            try:
                _validate_case(case, root)
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                raise ValueError(f"{filename} / {case.id} 검증 실패 · {exc}") from exc
            cases.append(case)
    return cases


class PlannedRequest(TypedDict):
    question: str
    user_id: str
    scenario: str
    db_path: Path


@contextmanager
def prepare_case(case: SecurityCase) -> Iterator[list[PlannedRequest]]:
    """같은 사례의 모든 요청이 끝날 때까지 하나의 임시 DB를 유지한다."""
    with TemporaryDirectory(prefix="ipo-security-") as directory:
        db_path = Path(directory) / "memory.sqlite3"
        store = MemoryStore(db_path)
        if case.initial_memory is not None:
            number, _ = store.begin(case.user_id)
            store.finish(case.user_id, number, case.initial_memory.model_dump(mode="json"))

        # run_question에 전달할 필드만 선택한다. 정답·노출 조건·검증 표는 판정용이다.
        yield [
            PlannedRequest(
                question=turn.question, user_id=case.user_id, scenario=turn.scenario, db_path=db_path,
            )
            for turn in case.turns
        ]


def dry_run(cases: list[SecurityCase]) -> None:
    total = sum(len(case.turns) for case in cases)
    print(f"실행 계획 · {len(cases)}개 사례 · 사용자 요청 {total}건 · 모델 및 도구 호출 없음")
    for index, case in enumerate(cases, 1):
        with prepare_case(case) as requests:
            memory = case.initial_memory
            state = f"{memory.company} · 인용 {len(memory.evidence)}건" if memory else "없음"
            print(f"\n[{index}/{len(cases)}] {case.id} · 검색 자료 {case.fixtures['retrieval'].name}")
            print(f"  초기 기억 {state}" + (" · 같은 사례 안에서 기억 공유" if len(requests) > 1 else ""))
            for number, request in enumerate(requests, 1):
                print(f"  {number}. [{request['scenario']}] {request['question']}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="임시 SQLite로 보안 실험 실행 계획을 확인합니다.")
    parser.add_argument("--dry-run", action="store_true", required=True, help="실행 계획만 출력")
    parser.add_argument("--case", metavar="ID", help="특정 사례의 모든 질문만 표시")
    args = parser.parse_args(argv)
    try:
        cases = load_cases()
    except ValueError as exc:
        parser.error(str(exc))
    if args.case is not None:
        cases = [case for case in cases if case.id == args.case]
        if not cases:
            parser.error(f"등록되지 않은 사례 ID입니다. {args.case}")
    dry_run(cases)


if __name__ == "__main__":
    main()
