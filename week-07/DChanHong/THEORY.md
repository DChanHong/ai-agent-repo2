# LLM Observability와 비용 최적화 이론 정리


## 1. Trace와 Span, Session(또는 Run과 Thread)은 각각 무엇을 나타내나요?

### Trace와 Span의 정의

Trace : 한 요청의 처리 과정에서 기록한 작업들을 연결한 **전체 실행 기록**입니다.

-> 사용자 요청을 받아 최종 응답을 반환하기까지의 흐름을 하나의 Trace로 볼 수 있습니다.

Span : Trace 안에서 **개별 작업 하나를 기록한 단위**입니다.

Ex) 첫 모델 호출, 검색 도구 실행, 검색 결과를 바탕으로 답변을 작성하는 모델 호출이 각각 하나의 Span이 될 수 있습니다.

**참고)** Span은 상위 작업과 하위 작업을 부모·자식 관계로 연결할 수 있습니다. 예를 들어 검색 도구가 내부에서 검색 API를 호출하면, **검색 도구 실행**이 부모 Span이고 **검색 API 호출**이 자식 Span입니다. 부모가 없는 최상위 Span을 **루트 Span**이라고 합니다.

### Session(Thread)과 Run(Span)의 정의

Session(Thread) : 같은 대화에 속한 여러 요청의 Trace를 묶은 **대화 단위**입니다.

-> 첫 질문과 후속 질문은 각각 별도의 Trace로 기록되며, 같은 대화에 속하면 하나의 Session으로 묶어 볼 수 있습니다.

참고) 같은 대화의 Trace를 묶는 단위를 Langfuse에서는 **Session**, LangSmith에서는 **Thread**라고 부릅니다.

Run(Span) : Trace 안에서 **개별 작업 하나를 기록한 단위**입니다.

-> 모델 호출 한 번이나 검색 도구 실행 한 번이 각각 하나의 Run이 될 수 있습니다.

참고) 개별 작업을 기록하는 단위를 LangSmith에서는 **Run**, OpenTelemetry에서는 **Span**이라고 부릅니다.
