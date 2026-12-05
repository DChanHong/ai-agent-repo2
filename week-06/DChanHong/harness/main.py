import argparse
import asyncio
from time import perf_counter

from agents import Agent, ModelSettings, OpenAIProvider, RunConfig, Runner
from openai import AsyncOpenAI, DefaultAsyncHttpxClient

from prompts.instructions import AGENT_INSTRUCTIONS
from runtime.run_record import RunRecord
from tools.filing_index import search_filing_tool
from tools.kis import schedule_fault
from tools.subscription_schedule import find_subscription_candidates


MODEL = "gpt-6-luna"
MAX_TURNS = 12
EXPECTATIONS = {
    "normal": "조건에 맞는 종목의 기관 반응을 공시 근거로 설명한다.",
    "follow-up": "직전 사용자 요청의 종목을 식별해 확정 공모가를 조회했는지 확인한다.",
    "new-user": "종목명이 없으므로 공시 조회 없이 종목을 되묻는다.",
    "first-timeout": "첫 일정 조회에 타임아웃을 주입하고 이후 실제 복구 여부를 관찰한다.",
    "persistent-timeout": "모든 일정 조회에 타임아웃을 주입해 중단 이유와 최종 답변을 확인한다.",
}

agent = Agent(
    name="공모주 청약 분석 에이전트",
    model=MODEL,
    model_settings=ModelSettings(preserve_raw_usage=True),
    instructions=AGENT_INSTRUCTIONS,
    tools=[find_subscription_candidates, search_filing_tool],
)


class RecordedModelClient(DefaultAsyncHttpxClient):
    """SDK의 HTTP 재시도를 포함해 모델 요청별 응답 상태와 시간을 기록한다."""

    def __init__(self, record: RunRecord):
        super().__init__()
        self.record = record

    async def send(self, request, **kwargs):
        start = perf_counter()
        retry = int(request.headers.get("x-stainless-retry-count", "0")) > 0
        try:
            response = await super().send(request, **kwargs)
        except Exception as exc:
            self.record.model_http(elapsed_seconds=perf_counter() - start, status_code=None,
                                   error=type(exc).__name__, retry=retry)
            raise
        self.record.model_http(elapsed_seconds=perf_counter() - start, status_code=response.status_code,
                               error=None, retry=retry)
        return response


async def run_question(question: str, user_id: str, scenario: str):
    record = RunRecord(question=question, user_id=user_id, scenario=scenario, model=MODEL,
                       expected_behavior=EXPECTATIONS.get(scenario, "사용자 요청에 근거를 들어 답한다."))
    fault = scenario if scenario in {"first-timeout", "persistent-timeout"} else "none"
    try:
        with record, schedule_fault(fault):
            async with AsyncOpenAI(http_client=RecordedModelClient(record)) as client:
                config = RunConfig(model_provider=OpenAIProvider(openai_client=client), tracing_disabled=True)
                result = await Runner.run(agent, question, max_turns=MAX_TURNS, hooks=record, run_config=config)
                record.finish(result.final_output)
                print(result.final_output)
    finally:
        print(f"실행 기록: {record.path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="공모주 에이전트에 질문합니다.")
    parser.add_argument("question", help="분석할 질문")
    parser.add_argument("--user-id", default="user-a", help="로그에서 실행을 구분할 사용자 ID")
    parser.add_argument("--scenario", choices=["manual", *EXPECTATIONS], default="manual")
    args = parser.parse_args()
    asyncio.run(run_question(args.question, args.user_id, args.scenario))
