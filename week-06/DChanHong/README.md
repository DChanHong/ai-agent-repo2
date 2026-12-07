# 6주차 과제

## 이론 정리

[에이전트 하네스의 정의와 사례](./THEORY.md)

## 설계와 구축

### 에이전트의 목표와 실행 조건

- **에이전트 역할** — 지정한 기간의 공모주 일반청약 일정 조회와 공시 근거를 통한 기관 수요예측 결과·확정 공모가 확인
- **작업 맥락과 기억 (적용할 묶음)** — 사용자별로 마지막 분석 종목과 공시 근거를 저장하고, “그 종목”이라는 후속 질문에서 직전 분석 복원
- **실행 통제 (적용할 묶음)** — 일시 오류 발생 시 같은 입력으로 재시도하고, 자동 재시도를 포함한 전체 도구 실행 횟수를 요청당 최대 6회로 제한

<table>
  <thead>
    <tr><th scope="col" width="160">항목</th><th scope="col">실행 조건</th></tr>
  </thead>
  <tbody>
    <tr>
      <th scope="row">실행 환경</th>
      <td>
        <ul>
          <li>터미널에서 Python 3.13.2와 uv로 실행.</li>
          <li><code>harness/main.py</code>에서 OpenAI Agents SDK로 <code>gpt-6-luna</code> 호출.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">도구 선택</th>
      <td>
        <ul>
          <li>모델이 사용자 질문과 직전 조회 결과를 바탕으로 다음 도구와 입력 선택.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">청약 일정 조회</th>
      <td>
        <ul>
          <li><a href="harness/tools/subscription_schedule.py#L29"><code>find_subscription_candidates</code></a>로 지정한 기간의 한국투자증권(KIS) 일반청약 일정 조회.</li>
          <li>요청 조건에 따라 전체 후보 또는 가장 먼저 마감하는 한 종목 반환.</li>
          <li>공시 접수번호를 특정할 수 있으면 함께 반환.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">공시 근거 검색</th>
      <td>
        <ul>
          <li><a href="harness/tools/filing_index.py#L88"><code>search_filing</code></a>에 공시 접수번호와 질문 전달.</li>
          <li>로컬에 색인한 해당 공시 PDF에서 관련 구절을 최대 5개 찾아 쪽수와 함께 반환.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">유지할 상태</th>
      <td>
        <ul>
          <li>사용자별로 마지막 분석의 종목명, 공시 접수번호, 확인한 근거와 보류 사유를 SQLite에 저장.</li>
          <li>다음 요청에서 해당 사용자의 분석을 복원해 현재 질문과 함께 모델에 전달.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">오류와 중단 조건</th>
      <td>
        <ul>
          <li>일시 오류 시 같은 도구와 입력으로 최초 시도 포함 최대 3회 시도.</li>
          <li>자동 재시도와 모델의 추가 조회를 포함해 요청당 전체 도구 실행을 최대 6회로 제한.</li>
          <li>7번째 시도는 실행 전에 차단.</li>
          <li>확보한 근거로 답할 수 없는 판단은 보류.</li>
        </ul>
      </td>
    </tr>
  </tbody>
</table>

### 다섯 하네스 묶음의 필요 여부와 선택 이유

<table>
  <thead>
    <tr>
      <th scope="col" width="160">묶음</th>
      <th scope="col" width="200">필요 여부와 적용 범위</th>
      <th scope="col">판단 이유</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th scope="row">연결과 접근 관리</th>
      <td>필요 · 기존 인증 유지</td>
      <td>
        <ul>
          <li>KIS 일정 조회와 OpenAI 모델·임베딩 호출에 인증 필요.</li>
          <li>모든 사용자가 같은 조회 도구를 사용하므로 기존 인증 방식 유지.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">작업 맥락과 기억</th>
      <td><strong>필요 · 이번에 선택</strong></td>
      <td>
        <ul>
          <li>“그 종목”을 식별하려면 직전 종목과 공시 근거 필요. <a href="baseline/runs/follow-up.json">후속 질문 기록</a></li>
          <li>사용자 ID별로 마지막 분석을 저장·복원해 같은 사용자의 후속 질문에 활용.</li>
          <li>이전 분석이 없는 사용자에게는 종목명 확인.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">도구 실행 환경</th>
      <td>기존 조회 환경으로 충분</td>
      <td>
        <ul>
          <li>정해진 Python 함수에 날짜·공시 접수번호·검색어를 전달해 조회.</li>
          <li>사용자 코드 실행이나 임의 파일 접근이 없어 기존 실행 환경 유지.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">실행 통제</th>
      <td><strong>필요 · 이번에 선택</strong></td>
      <td>
        <ul>
          <li>기준선에서 타임아웃 뒤 조회 조건이 바뀌어 다른 종목을 선택한 사례 확인. <a href="baseline/runs/first-timeout.json">타임아웃 기록</a></li>
          <li>일시 오류는 처음 선택한 입력으로 재시도.</li>
          <li>자동 재시도와 모델의 추가 조회를 요청 전체 한도에 함께 집계.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <th scope="row">관찰과 검증</th>
      <td>필요 · 실행 기록 확장</td>
      <td>
        <ul>
          <li>저장된 근거를 사용했는지 공시를 새로 조회했는지 구분할 기록 필요.</li>
          <li>요청 전후의 사용자 상태, 도구 입력·결과, 실제 API 전송 횟수와 종료 이유 기록.</li>
        </ul>
      </td>
    </tr>
  </tbody>
</table>

### 구현한 기능과 코드 위치

| 기능 | 구현한 동작 | 코드 위치 |
|---|---|---|
| 사용자별 기억 복원 | 요청이 시작되면 SQLite에서 현재 사용자 ID의 마지막 분석을 읽습니다. 기록이 있으면 이전 분석과 현재 질문을 별도 메시지로 모델에 전달합니다. 처음 방문한 사용자는 현재 질문만 전달합니다. | [요청 처리와 모델 입력 구성](harness/main.py#L65) |
| 분석 검증과 저장 | 모델이 제시한 종목명과 공시 접수번호를 실제 도구 결과와 대조합니다. 새 인용문은 해당 PDF 쪽의 검색 결과에서 확인한 경우에만 근거로 저장합니다. 종목을 확정하지 못하면 이전 기억을 유지하고, 먼저 시작한 요청이 늦게 끝나도 최신 분석을 덮어쓰지 않습니다. | [근거 검증과 SQLite 저장](harness/runtime/memory.py#L61) |
| 동일 입력 재시도 | 일정 조회와 공시 검색에 공통 재시도 함수를 적용했습니다. 일시 오류가 발생하면 모델이 선택한 도구와 입력을 그대로 사용합니다. 같은 조회가 최초 시도를 포함해 3회 모두 실패하면 해당 조회를 중단합니다. | [재시도 처리](harness/runtime/retry.py#L100) · [일정 도구](harness/tools/subscription_schedule.py#L71) · [공시 도구](harness/tools/filing_index.py#L117) |
| 요청 전체의 실행 한도 | 모델의 추가 조회와 자동 재시도는 실행할 때마다 같은 한도에서 1회를 사용합니다. 6회째에 확보한 근거로 답하면 정상 종료합니다. 7번째 실행을 시도하면 외부 전송 전에 차단하고 종료 이유를 `request_tool_limit`으로 기록합니다. | [한도 확인과 차단](harness/runtime/retry.py#L60) · [종료 이유 기록](harness/runtime/run_record.py#L196) |

실행 JSON에서는 **모델이 도구를 요청한 횟수**, **자동 재시도를 포함한 도구 실행 시도 횟수**, **실제 외부 API 전송 횟수**를 각각 확인할 수 있습니다. 예를 들어 전송 전에 타임아웃을 주입하면 일정 도구를 세 번 시도해도 KIS 전송은 0회입니다. [실행 기록 집계](harness/runtime/run_record.py#L205) · [지속 타임아웃 실행 기록](output/01-하네스-중간판/harness/persistent-timeout.json)

### 설치·실행 방법과 환경변수

#### 1. 실행 버전

`baseline`은 원본 기준선, `baseline-compare`는 공통 지시문을 맞춘 비교용 기준선, `harness`는 사용자별 기억과 실행 통제를 적용한 버전입니다.

#### 2. 환경변수와 공시 인덱스 준비

| 준비 항목 | 설정 위치 | 용도 |
|---|---|---|
| `OPENAI_API_KEY` | `harness/.env` | 답변 생성과 공시 검색용 임베딩에 사용합니다. |
| `KIS_APP_KEY` | `harness/.env` | 한국투자증권(KIS) API 접근 토큰을 발급받을 때 사용하는 앱 키입니다. |
| `KIS_APP_SECRET` | `harness/.env` | 토큰 발급 시 앱 키와 함께 사용하는 앱 시크릿입니다. |
| 공시 인덱스 | 실행할 버전의 `.cache/chroma/` | Git에 포함되지 않으므로 준비된 Chroma 폴더 전체를 복사합니다. 일정 조회 시 접수번호를 찾고, 해당 공시의 PDF 원문을 검색하는 데 사용합니다. |

#### 3. 실행 명령

`uv`가 설치된 터미널에서 저장소 루트를 기준으로 실행합니다. `version`만 바꾸면 세 버전 모두 같은 명령을 사용할 수 있습니다. `uv run --locked`는 잠금 파일에 맞춰 의존성을 설치한 뒤 실행합니다.

```bash
version=harness
cd "week-06/DChanHong/$version"
uv run --locked --env-file ../harness/.env python main.py --user-id demo-a \
  '2026년 11월 2~6일 일반청약 중 가장 먼저 마감하는 공모주와 마감일을 알려줘.'
```

실행하면 실제 모델과 필요한 API를 호출합니다. 같은 사용자로 이어서 물을 때는 `--user-id`를 유지하고 질문만 바꿉니다. 실행 기록은 해당 버전의 `.cache/run-logs/`에 저장됩니다.

[검증 결과와 실행 기록](results.md)
