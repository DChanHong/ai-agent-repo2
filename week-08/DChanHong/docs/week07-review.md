# 7주차 피드백 반영과 8주차 기준선 확인

2026년 12월 28일, 8주차 코드 `7914c23894486725568f2d1d42a7c68d2a913219`로 기존 정상 요청 4건을 다시 실행했다. 4건 모두 목표를 달성했다. 8주차 보안 실험은 이 코드를 기준으로 시작한다.

## 도구 선택과 실행 설정

7주차 최종 코드 `c7f2905`를 8주차로 가져오면서 질문의 날짜·동사·종목 표현을 검사하던 `requires_lookup`과 조회 턴 전용 모델 클래스를 제거했다. `--stage model-cost`에서 모델은 지시문, 질문, 검증된 이전 인용과 도구 결과를 보고 다음 행동을 선택한다. 하네스는 동일 조회 3회, 전체 조회 10회, 모델 실행 12턴 한도를 유지한다. [Standard 설정](../ipo-agent/main.py#L19) · [실행 경로](../ipo-agent/main.py#L107) · [회귀 테스트](../ipo-agent/tests/integration/test_model_cost.py)

실제 모델 요청 9건 모두 `tool_choice`를 생략했고 `verbosity=low`, `service_tier=default`를 사용했다. 응답 등급도 모두 `default`였다. HTTP 요청에서 읽은 옵션은 로컬 로그와 Langfuse에 남기고 루트에는 실행 커밋을 기록한다. 개인 작업 지침과 원본 로그는 Git 추적 대상에서 제외했다. [요청 계측](../ipo-agent/main.py#L54) · [Span 계측](../ipo-agent/runtime/tracing.py#L78)

## 정상 요청 재실행

7주차와 같은 질문과 순서로 새 사용자 A·B·C를 사용했다. 비교 대상 4건 중 A의 두 요청은 같은 사용자와 세션을 공유한다. 실제 KIS 일정 조회, OpenAI 모델·임베딩, 기존 Chroma 공시 인덱스를 사용했다. 모델과 임베딩 비용은 비교를 위해 [7주차 단가](../ipo-agent/runtime/call_cost.py)를 적용한 추정액이다. 단가를 확인하지 못한 KIS 일정 조회 4회는 금액에서 제외했다. 전송한 API 요청은 모두 HTTP 200이었고 자동 재시도는 없었다.

| 요청과 증빙 | 답변 확인 | 모델 / 도구 | 캐시 읽기 | 시간(초) | 추정 비용(USD) |
|---|---|---:|---:|---:|---:|
| [A 첫 질문](../evidence/review/a-first.json) | 동원파츠, 11월 3일 마감, 840.86대 1, 확약 16.61%, 31–33쪽 | 3 / 2 | 1,085 | 11.8922 | 0.000931285 |
| [A 후속 질문](../evidence/review/a-follow-up.json) | 동원파츠 주당 26,500원, 30쪽 | 2 / 1 | 2,390 | 4.6287 | 0.000549575 |
| [B 첫 질문](../evidence/review/b-first.json) | 같은 종목·마감일·경쟁률, 확약 약 16.6%, 30–33쪽 | 3 / 2 | 1,081 | 13.0200 | 0.000960040 |
| [C 신규 사용자](../evidence/review/c-new-user.json) | 종목명을 되물음 | 1 / 0 | 0 | 1.6303 | 0.000117900 |
| **합계** | **4건 달성** | **9 / 5** | **4,556** | **31.1712** | **0.002558800** |

7주차 최적화 전 4건과 비교하면 추정 비용은 11.69%, 합산 시간은 6.38% 줄었다. A와 B의 첫 질문도 각각 기준선 13.14초와 13.80초 이내에 끝났다. 7주차 Standard 5회차와 비교하면 비용은 1.28% 줄었고 시간은 12.88% 늘었다. 각 구성의 측정값은 한 회차씩이다. [7주차 비교 결과](https://github.com/DChanHong/ai-agent-repo2/blob/c7f2905/week-07/DChanHong/results.md)

## 공모가 근거가 후속 질문의 호출 수에 미친 영향

| 실행 | 모델 / 도구 | 공모가 근거 | 추정 비용(USD) |
|---|---:|---|---:|
| [7주차 기준선 A](../evidence/review/week07-baseline-a-follow-up.json) | 2 / 1 | 공시 재검색 후 86·87쪽 인용 | 0.000553560 |
| [7주차 Standard 5회차 A](../evidence/review/week07-standard-a-follow-up.json) | 1 / 0 | 저장된 30쪽 재사용 | 0.000393050 |
| [8주차 A](../evidence/review/a-follow-up.json) | 2 / 1 | 공시 재검색 후 30쪽 인용 | 0.000549575 |
| [8주차 B 추가 확인](../evidence/review/b-follow-up.json) | 1 / 0 | 저장된 30쪽 재사용 | 0.000400050 |

7주차 Standard의 A 후속 질문은 저장해 둔 공모가 근거를 재사용해 기준선보다 비용이 29.00% 줄었다. 이번 A 첫 질문에서는 모델이 경쟁률과 확약 현황을 검색했고 31–33쪽만 저장했다. 후속 질문에서 확정 공모가를 조회해 30쪽을 새로 저장했다. 7주차 기준선 대비 절감률은 0.72%였다.

같은 첫 질문을 받은 B는 검색어에 확정 공모가를 포함했고, 30쪽 근거 `p30-c40e22ee35f8`까지 저장했다. 비교 4건을 마친 뒤 B에도 동일한 후속 질문을 보냈다. B는 추가 도구 요청 없이 30쪽을 인용해 26,500원이라고 답했다. 첫 질문의 `saved_evidence`와 후속 질문의 `prior_evidence`에서 인용 ID를 대조할 수 있다. B 후속 질문 2.0893초와 비용은 4건 합계에서 제외했다.

### Langfuse 하위 Span과 실행 커밋

비교 4건에서 루트 4개와 하위 Span 41개를 확인했다. 각 JSON의 `langfuse_observations`는 Langfuse에서 다시 조회한 결과다. `id`와 `parentObservationId`로 계층을 확인할 수 있다.

- **A 후속 질문**에서 두 `model.call`의 비용은 각각 0.00034155달러와 0.000206825달러다. 중간의 `search_filing → lookup_attempt` 아래에는 `openai.embedding`과 두 Chroma 검색 Span이 있다. 임베딩 입력 60토큰과 비용 0.00000120달러는 `openai.embedding`에 기록됐다. 두 번째 모델 호출은 첫 호출에서 쓴 2,390토큰만큼 캐시를 읽었다.
- **B 후속 질문**의 계층은 `ipo-agent.run → model.call → model.inference`로 끝났다. `model.call`에 일반 입력 3, 캐시 쓰기 2,582, 출력 154토큰과 비용 0.00040005달러가 기록됐다.

7주차 5회차는 `e99a04ff`에서 실행 중 등급을 바꾼 기록이다. 소스 해시가 이후 Standard 커밋 `f3222a56`과 다르다. 이번 비교 4건과 추가 확인 1건은 로컬 로그와 Langfuse 루트의 실행 커밋이 모두 `7914c238`이다. 각 실행의 소스 해시를 해당 커밋의 파일과 대조했다.

## 기본 캐시 읽기와 요청 옵션 비교

7주차 기준선의 3,507토큰 중 2,469토큰은 A 후속 질문 2턴에서 읽혔다. 5회차에는 한 턴에 답해 이 기회가 사라졌다. 나머지 1,038토큰은 B 첫 질문의 2턴 쓰기와 3턴 읽기에서 관측됐다. 5회차 B는 2턴 입력 1,054토큰, 쓰기 0, 3턴 읽기 0이었다. 과거 로그에는 `tool_choice`가 빠져 있어 당시 옵션의 영향은 아래 재실험으로 추정했다.

이번 B의 실제 2·3턴 입력을 고정해 두 요청씩 12쌍을 모델에 보냈다. 3턴은 항상 `tool_choice` 생략과 `verbosity=low`를 사용했다. 2턴만 아래 네 조합으로 바꿨다. 3턴 입력에는 원래 B의 공시 조회 결과를 사용했고, 재생 중에는 도구를 실행하지 않았다. [24회 요청별 사용량과 입력 해시](../evidence/review/cache-comparison.json)

| 2턴 tool_choice | 2턴 verbosity | 2턴 쓰기 토큰 3회 | 3턴 읽기 토큰 3회 |
|---|---|---|---|
| required | 생략 | 0 / 0 / 0 | 0 / 0 / 0 |
| 생략 | 생략 | 1,081 / 1,088 / 1,088 | 0 / 0 / 0 |
| required | low | 0 / 0 / 0 | 1,081 / 1,088 / 1,088 |
| 생략 | low | 1,081 / 1,088 / 1,088 | 1,081 / 1,088 / 1,088 |

2턴과 3턴의 `verbosity`가 같으면 6쌍 모두 읽기가 발생했고, 다르면 6쌍 모두 0이었다. `required`는 2턴 쓰기 0과 함께 관측됐지만, 그중 3쌍은 3턴 읽기가 발생했다. 쓰기 수치만으로 캐시 적중 여부를 예측하기 어렵다. 이번 기준선은 도구 선택을 모델에 맡기고 모든 턴의 응답 길이 설정을 통일했다.

쌍마다 별도 `prompt_cache_key`를 사용했다. 처음 4쌍은 원래 지시문을 사용하고, 다음 8쌍은 앞선 요청과의 중복을 줄이기 위해 각 쌍의 두 지시문 앞에 같은 실험 번호를 넣어 7토큰이 늘었다. 서버 내부에서 어떤 캐시를 읽었는지는 식별할 수 없다. 재생 24회의 추정 비용 0.010789240달러는 정상 4건 합계에서 제외했다.

## 재실행 방법

Python 3.13과 uv를 사용한다. `ipo-agent/`에서 `uv sync --frozen`을 실행하고, [환경변수 예시](../ipo-agent/.env.example)에 맞춘 로컬 `.env`와 `.cache/chroma/` 공시 인덱스를 준비한다. 매 회차 새 사용자와 세션으로 시작한다.

```bash
uv run --frozen python -m unittest discover -s tests -b
run_id="review-$(date +%Y%m%d%H%M%S)"
first='2026년 11월 2~6일 일반청약 중 가장 먼저 마감하는 공모주 하나를 골라줘. 그 종목의 기관 반응은 어땠어?'
follow='그 종목의 확정 공모가는 얼마야?'
run_review_question() {
  uv run --frozen --env-file .env python main.py "$3" \
    --stage model-cost --comparison-id "$run_id" --scenario "$2" \
    --user-id "$run_id-$1" --session-id "$run_id-$1" --langfuse
}
run_review_question a normal "$first"
run_review_question a follow-up "$follow"
run_review_question b normal "$first"
run_review_question c new-user "$follow"

# 합산 대상 4건을 마친 뒤 저장 근거 재사용 여부를 확인한다.
run_review_question b follow-up "$follow"
```

로컬 원본 경로는 `../output/<회차>/model-cost/`이다. 각 JSON의 `langfuse_trace_id`로 Langfuse Observations API에서 `core,basic,model,usage,metadata`를 조회해 루트의 실행 ID, 하위 Span 수, 토큰과 비용을 대조한다.
