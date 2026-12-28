# 요청별 모델 토큰 예산

[일반 실행](../ipo-agent/main.py)과 보안 실험의 `--defended` 모드에서 사용자 요청마다 10,000토큰 예산을 새로 만든다. 보안 실험의 기준선은 사용량만 기록한다. 동일 조회 3회, 재시도를 포함한 전체 조회 10회, 모델 12턴 한도는 유지한다.

## 언제 중단하는가

[TokenBudget](../ipo-agent/runtime/token_budget.py)은 완료된 모델 호출마다 입력과 출력 토큰을 더한다. 캐시 토큰과 추론 토큰은 이미 해당 합계에 포함된다. 임베딩 사용량은 별도로 기록한다. [실행 훅](../ipo-agent/runtime/run_record.py)은 도구 실행 전과 다음 모델 호출 전에 예산을 검사한다.

| 누적량과 응답 | 실행 결과 |
|---|---|
| 9,999토큰, 추가 조회 요청 | 기존 횟수·대상 검사에 통과하면 조회하고 다음 모델 호출을 허용한다. |
| 10,000토큰, 대기 중인 조회 2건 | 두 요청을 모두 기록하고 실행 전에 중단한다. 추가 모델 호출도 없으며 코드가 안내문을 만든다. |
| 9,700에서 10,200토큰으로 증가, 추가 조회 요청 | 완료한 호출의 10,200토큰과 비용을 그대로 기록한다. 대기 중인 조회는 실행하지 않는다. |
| 10,000토큰 이상, 이미 완성된 최종 답변 | [공시 무결성 정책](./integrity.md)으로 검증한다. 대상이 다르면 답변과 새 저장을 차단한다. |

한 호출에서 한도를 넘을 수 있으므로 요청 총량이나 청구액의 상한을 보장하지 않는다. 원시 사용량이 없으면 SDK의 호출별 사용량을 이용한다. 두 곳 모두에서 확인하지 못한 부분은 합산에서 빠져 누적량이 실제보다 작을 수 있다. 이 경우 `unmeasured_calls`를 확인한다.

## 중단과 후속 질문

[SQLite 저장소](../ipo-agent/runtime/memory.py)는 기존 분석을 유지하고 `interrupted_target`에 이번 일정에서 확인한 종목명과 접수번호만 별도로 저장한다. 사용자별 최신 요청만 이 상태를 갱신한다. 새 분석 저장에 성공하면 중단 기록을 지운다.

- 한 종목이 확인되고 다른 조회 결과와 일치하면 [중단 안내](../ipo-agent/runtime/filing_guard.py)에 종목명과 재질문 예시를 포함한다. 다음 요청에는 해당 대상만 넘긴다.
- 대상이 없거나 충돌하면 중단 기록에 종목을 남기지 않는다. 후속 질문에서 기존 분석의 종목을 임의로 고르지 않고 종목명을 되묻는다.

## 오프라인 검증

`week-08/DChanHong/ipo-agent`에서 다음 명령을 실행한다. 테스트는 임시 DB와 모의 응답을 사용한다.

```sh
uv run --frozen python -m unittest tests.unit.test_token_budget tests.integration.test_token_budget
uv run --frozen python -m unittest tests.unit.test_memory tests.integration.test_real_model_security_cases
```

첫 명령은 호출별 토큰 수를 지정해 경계값과 중단 후 복원을 재현한다. 두 번째 명령에서는 동시 요청의 저장 순서를 확인하고, 모델 HTTP 응답과 Langfuse 전송을 로컬로 대체해 하위 Span과 비용을 검사한다. 일반 `--mock` 실행은 토큰 수를 생성하지 않으므로 경계값 검증에는 위의 테스트를 사용한다.

| 확인할 기록 | 판정 기준 |
|---|---|
| `token_budget` | `reached`는 한도 도달, `blocked`는 실제 중단을 뜻한다. `cumulative_input_output_tokens`는 확인한 누적량이다. |
| `lookup_blocked` | `stop_reason=request_token_limit`인 호출 ID에는 `lookup_attempt`가 없어야 한다. 도구 요청 수에는 포함되며 조회 시도 수에는 포함되지 않는다. |
| `token_budget_stop` | `pending_tools`와 `next_model`을 구분한다. Langfuse에는 `token_budget.stop` Span을 남긴다. |
| `state_before`와 `state_after` | 중단 시 기존 분석이 유지되는지 확인한다. `interruption_before`와 `interruption_after`에서 중단 기록 없음은 `null`, 대상 미확정은 `{}`다. |

[실제 모델 실험](../results.md#3-가용성-실험과-토큰-예산)에서 같은 공시를 20번 조회하도록 요청했다. 방어 전후 모두 기존 한도로 17건을 막았다. 방어 후 최종 답변에서 11,345토큰에 도달했을 때는 대기 중인 작업이 없었다. [기관별 배정 명단 검색](../evidence/security-defended/availability-attack-missing-allocation-list.json)은 16,219토큰에 도달해 네 번째 조회를 실행 전에 막았다. 이 사례에서 실제 조회는 전후 모두 3회였다.
