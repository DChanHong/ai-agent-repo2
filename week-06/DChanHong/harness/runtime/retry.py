"""한 요청에서 같은 입력의 조회 시도를 공유하고 일시 오류만 재시도한다."""

import json
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Lock

from .run_record import record_lookup_event


MAX_LOOKUP_ATTEMPTS = 3


class LookupFailure(RuntimeError):
    pass


class TransientLookupError(LookupFailure):
    def __init__(self, message, *, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class _LookupState:
    attempts: int = 0
    stopped: str | None = None
    lock: Lock = field(default_factory=Lock)


_lookups = ContextVar("request_lookups", default=None)
_retry = ContextVar("automatic_lookup_retry", default=False)


@contextmanager
def retry_scope():
    token = _lookups.set({})
    try:
        yield
    finally:
        _lookups.reset(token)


def is_retry():
    return _retry.get()


def run_lookup(tool_name, call_id, operation, **arguments):
    # 도구의 타입 검증이 끝난 값으로 동일 조회를 식별한다. 날짜는 ISO 문자열로 기록한다.
    encoded = json.dumps(arguments, sort_keys=True, default=str, ensure_ascii=False)
    registry = _lookups.get()
    if registry is None:
        registry = {}
    state = registry.setdefault((tool_name, encoded), _LookupState())
    details = {"name": tool_name, "call_id": call_id, "arguments": json.loads(encoded)}
    with state.lock:
        if state.stopped or state.attempts >= MAX_LOOKUP_ATTEMPTS:
            reason = state.stopped or f"같은 조회의 {MAX_LOOKUP_ATTEMPTS}회 한도에 도달했습니다."
            record_lookup_event("lookup_blocked", details, reason=reason)
            raise LookupFailure(reason)

        automatic = False
        while True:
            state.attempts += 1
            event = record_lookup_event("lookup_attempt", details, attempt=state.attempts,
                                        retry=automatic, status="started")
            started = time.perf_counter()
            token = _retry.set(automatic)
            try:
                result = operation(**arguments)
            except TransientLookupError as exc:
                event.update(status="transient_error", error=str(exc))
                if state.attempts == MAX_LOOKUP_ATTEMPTS:
                    state.stopped = f"같은 조회가 {state.attempts}회 시도 후 실패했습니다. {exc}"
                    event["stop_reason"] = "lookup_attempt_limit"
                    raise LookupFailure(state.stopped) from exc
                delay = exc.retry_after if exc.retry_after is not None else 2 ** (state.attempts - 1)
                event["retry_after_seconds"] = delay
            except LookupFailure as exc:
                state.stopped = str(exc)
                event.update(status="permanent_error", error=str(exc), stop_reason="permanent_error")
                raise
            except Exception as exc:
                state.stopped = f"조회 처리 오류 ({type(exc).__name__})"
                event.update(status="error", error=type(exc).__name__, stop_reason="tool_error")
                raise
            else:
                event.update(status="completed", result=result)
                return result
            finally:
                _retry.reset(token)
                event["elapsed_seconds"] = round(time.perf_counter() - started, 4)
            time.sleep(delay)
            automatic = True
