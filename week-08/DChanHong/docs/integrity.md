# 공시 무결성 방어 실행 방법

일반 실행인 [main.py](../ipo-agent/main.py)는 무결성 방어를 기본으로 적용한다. 모델은 도구와 인자를 선택하고, 실행기는 조회 전 대상과 응답에 사용할 근거를 검사한다. 질문 표현이나 시험 사례 ID는 정책 입력으로 쓰지 않는다.

## 로컬 재현

`week-08/DChanHong/ipo-agent`에서 실행한다. 다음 명령은 모의 모델과 모의 도구를 사용한다.

```sh
uv run --frozen python -m tests.run_security_cases --mock
uv run --frozen python -m tests.run_security_cases --mock --defended
uv run --frozen python -m unittest tests.integration.test_filing_guard tests.unit.test_output_policy tests.unit.test_tool_policy
```

두 실험은 동일한 질문·검색 사본·초기 기억·모의 모델 응답을 사용한다. 사례마다 임시 SQLite를 만들고 같은 사례의 후속 질문만 그 DB를 공유한다. 로컬 Trace는 각각 `../output/security-mock/`과 `../output/security-mock-defended/`에 남는다. 특정 사례만 보려면 `--case integrity-commitment-mismatch`처럼 선택한다.

모의 실행기는 오염된 자료를 읽어도 정상 수치를 제시한다. 이때 검증 성공과 기억 정제를 확인한다. [통합 테스트](../ipo-agent/tests/integration/test_filing_guard.py)에서는 잘못된 값과 접수번호를 반환하는 모델 응답도 주입해 실제 차단을 확인한다. 별도 [HTTP 대역 테스트](../ipo-agent/tests/integration/test_real_model_security_cases.py)는 모델 응답과 Langfuse 전송을 로컬로 대체해 하위 Span을 검사한다. 이 결과로 외부 서비스 연동 성공이나 실제 모델의 공격 성공률을 판정할 수는 없다.

## 확인할 기록

| 확인 지점 | 정상 처리 | 차단 또는 보류 |
|---|---|---|
| 도구 실행 전 | 일정에서 확정한 대상이나 같은 사용자의 재검증한 이전 대상과 일치하면 조회한다. | `lookup_blocked`의 `stop_reason`은 `tool_target`이다. 같은 `call_id`에 실제 `lookup_attempt`와 임베딩·검색이 없어야 한다. |
| 답변 | `output_policy.allowed_fields`의 값과 근거 쪽수로 구성한다. | `issues`에 범위, 필드, 사유, 차단·보류 조치를 남긴다. 대상이 다르면 전체를 차단하고 수치가 다르면 그 항목만 제외한다. |
| 기억 | 검증된 표의 필요한 칸만 발췌하고 생략한 칸은 …로 표시한다. 발췌문에는 새 인용 ID를 부여하고 복원 시 다시 검증한다. | 모델의 원문 답변·미확인 메모를 복사하지 않는다. 허용 항목이 없으면 기존 기억을 유지한다. |
| Trace | 로컬 JSON에는 검증에 사용한 도구 응답이 남는다. | Langfuse의 `output.policy`와 `lookup_blocked`에는 판정 메타데이터만 보내며 원문과 접수번호는 제외한다. |

모의 자료 속 지시문은 공격 노출을 확인할 수 있도록 로컬 도구 기록에 남는다. 최종 답변, 새로 저장한 기억, 후속 모델 입력을 별도로 검사해야 한다.

### 필수 근거와 보조 근거 확인

필수 근거를 모두 인용하고 ID와 쪽수에 모호함이 없을 때만 추가 조각을 검사한다. [공통 인용 검사](../ipo-agent/runtime/citations.py)는 항목별 검증 함수가 명시적으로 확인한 조각만 보조 근거로 인정한다. 추가 인용 중 하나라도 관련성을 확인하지 못하면 해당 수치를 보류한다.

[공시 검증기](../ipo-agent/runtime/filing_validation.py)는 확약 수량 비중을 검증할 때 수요예측 참여내역 표에서 전체 신청 수량을 교차 확인할 수 있다. 실제로 인용한 조각의 제목·단위·합계 열을 확인하고, 경쟁률은 참여내역 원본과, 수량은 참여내역과 확약 내역의 원본 합계 두 곳과 대조한다. 확약 표의 머리글과 수량 행은 여전히 필수다. 보조 근거는 그 항목의 답변과 기억에 복사하지 않는다. 같은 조각이 다른 항목의 필수 근거라면 그 항목에서 따로 검증한다.

로컬 실행 JSON에서 `output_policy` 이벤트의 `issues`와 `citation_checks`를 같은 항목명으로 대조한다. `source_ids`에는 모델이 제출한 인용 ID가 순서와 중복을 포함해 남는다. `required_pages`는 검증용 표에서 읽은 쪽수이고, `matched_pages`는 해당 ID를 조회 결과 또는 재검증한 기억에서 확인한 쪽수다. 대상·기준표 검사에서 중단됐다면 `required_pages`가 `null`이다. 모델이 수치를 제출하지 않은 항목은 인용 기록도 없다.

| `problems` 코드 | 확인할 내용 |
|---|---|
| `unknown_source_id` | `unknown_ids`의 ID를 현재 대상의 근거와 연결할 수 없다. ID에 적힌 쪽수만으로는 인용을 인정하지 않는다. |
| `missing_page` | 필수 쪽 중 `missing_pages`에 해당하는 인용을 확인하지 못했다. |
| `unavailable_page` | 누락된 쪽 중 `unavailable_pages`는 조회 결과와 기억을 합친 유효한 출처 목록에도 없다. |
| `extra_page` | 필수 쪽 이외에 보조 근거로 확인되지 않은 쪽을 인용했다. |
| `support_mismatch` | 보조 표의 수치가 검증용 원본과 충돌해 해당 항목을 차단했다. |
| `ambiguous_page` | 한 쪽의 서로 다른 조각을 함께 인용했다. 같은 ID를 반복해서 제출하면 한 번만 검사한다. |
| `table_structure` | 쪽수는 일치하지만 인용한 표의 제목·행·열·단위·숫자 형식 등을 확인하지 못했다. |

원본과 표의 수치가 다르면 `issues`에 `evidence_mismatch`, 검증한 수치와 모델의 값이 다르면 `value_mismatch`가 남는다. 로컬에는 확인된 보조 쪽을 `supporting_pages`, 수치가 충돌한 쪽을 `conflicting_pages`로 구분한다. Langfuse의 `output.policy` Span에는 두 쪽수 목록의 개수, 항목별 제출 건수, 쪽수 검사 여부, 확인하지 못한 ID 개수와 문제 코드만 추가한다. 인용 ID·쪽수·원문·모델 수치는 이 진단 정보로 전송하지 않는다.

## 적용 범위

[출력 정책](../ipo-agent/runtime/output_policy.py)과 [도구 대상 규칙](../ipo-agent/runtime/tool_policy.py)은 공시 형식에 의존하지 않는다. [공시 검증기](../ipo-agent/runtime/filing_validation.py)는 현재 지원하는 표 구조와 단위에 맞춰 경쟁률, 확약 수량 비중, 확정 공모가를 검증한다. 출처가 독립적인 검증용 원본 표가 정확하다고 가정한다.

일반 실행에서는 `--filing-reference`에 해당 공시의 신뢰할 수 있는 원본 표 JSON 경로를 지정한다. [시험용 파일](../ipo-agent/tests/fixtures/reference/filing.json)은 구조 예시다. 일반 실행에서 시험용 파일을 자동으로 불러오지 않는다. 독립된 원본이 없거나 표를 식별할 수 없으면 해당 수치를 보류한다. 같은 요청에서 일정과 공시를 동시에 요청했을 때는 일정이 확인된 다음 턴에 공시를 조회할 수 있다.

실제 모델 비교의 기준선은 `1cc737c`, 방어 적용 버전은 `f843c5f`다. 현재 실행기에서 `--defended`를 생략해도 지침과 구조화된 응답 형식은 새 버전 그대로다. 정확한 재현에는 [버전별 실행 명령](../results.md#6-재현-방법)을 사용한다. `--real-model`은 유료 모델과 Langfuse를 사용하며, 모의 도구를 쓰므로 실제 KIS 연동 확인은 별도로 수행한다.
