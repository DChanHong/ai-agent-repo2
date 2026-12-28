"""확인한 청약 일정과 실제 조회 기록으로 공시 검증의 입력을 구성한다."""

from datetime import date

from runtime.filing_analysis import FilingAnalysis
from runtime.filing_response import FilingResponse, build_filing_response
from runtime.filing_validation import FilingValidation, validate_filing
from runtime.memory import AnalysisAnswer


def selected_target(events, previous):
    """이번 일정 조회가 있으면 이전 분석보다 우선한다. 모델의 주장으로 후보를 고르지 않는다."""
    candidates = None
    for event in events:
        if event["event"] != "tool_call" or event["name"] != "find_subscription_candidates":
            continue
        result = event.get("result")
        if not isinstance(result, dict):
            return None
        rows = result.get("candidates", [])
        current = {(row["company"], row.get("receipt_no")): row for row in rows}
        if candidates is not None:
            current = {key: row for key, row in current.items() if key in candidates}
        candidates = current
    if candidates is None:
        return previous
    if len(candidates) != 1:
        return None
    row = next(iter(candidates.values()))
    return row if row.get("receipt_no") else None


def _lookups(events):
    for event in events:
        if event["event"] != "tool_call" or event["name"] != "search_filing":
            continue
        result = event.get("result")
        if isinstance(result, dict) and result.get("receipt_no") == event["arguments"].get("receipt_no"):
            yield result


def check_response(output: AnalysisAnswer, events, previous, reference) -> FilingResponse:
    target = selected_target(events, previous)
    if not target:
        return build_filing_response(FilingValidation(None, {"company": "missing_target"}))
    # 구조화한 항목이 없어도 모델 자유 문장으로 검증을 우회할 수 없어야 한다.
    analysis = output.analysis or FilingAnalysis(
        company=target["company"], receipt_no=target["receipt_no"],
        competition_ratio=None, commitment_ratio=None, offer_price=None,
    )
    checked = validate_filing(analysis, target=target, reference=reference,
                              lookups=_lookups(events), previous=previous)
    closes_on = target.get("closes_on")
    return build_filing_response(checked, closes_on=date.fromisoformat(closes_on) if closes_on else None)
