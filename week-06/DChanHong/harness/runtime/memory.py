"""사용자별 마지막 분석을 SQLite에 저장하고 다음 요청에서 복원한다."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from runtime import CACHE_ROOT


DB_PATH = CACHE_ROOT / "memory.sqlite3"


class MemoryStore:
    def __init__(self, path: Path = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS user_memory (
                    user_id       TEXT PRIMARY KEY,
                    request_no    INTEGER NOT NULL,
                    analysis_json TEXT
                )
            """)

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def begin(self, user_id: str) -> tuple[int, dict | None]:
        """한 트랜잭션에서 요청 번호를 발급하고 이전 분석을 읽는다."""
        if not user_id.strip():
            raise ValueError("사용자 ID가 비어 있습니다.")

        with closing(self._connect()) as db, db:
            db.execute("""
                INSERT INTO user_memory (user_id, request_no)
                VALUES (?, 1)
                ON CONFLICT(user_id) DO UPDATE SET request_no = request_no + 1
            """, (user_id,))
            request_no, raw = db.execute("""
                SELECT request_no, analysis_json FROM user_memory WHERE user_id = ?
            """, (user_id,)).fetchone()
        return request_no, json.loads(raw) if raw is not None else None

    def finish(
        self, user_id: str, request_no: int, analysis: dict | None,
    ) -> tuple[str, dict | None]:
        """최신 요청의 분석만 저장하고, 처리 상태와 실제 저장값을 돌려준다."""
        if analysis is not None:
            company = analysis.get("company")
            receipt = analysis.get("receipt_no")
            if not isinstance(company, str) or not company.strip():
                raise ValueError("저장할 분석에 종목명이 필요합니다.")
            if not (isinstance(receipt, str) and len(receipt) == 14
                    and receipt.isascii() and receipt.isdigit()):
                raise ValueError("저장할 분석에 14자리 공시 접수번호가 필요합니다.")

        with closing(self._connect()) as db, db:
            status = "unchanged"
            if analysis is not None:
                updated = db.execute("""
                    UPDATE user_memory SET analysis_json = ?
                    WHERE user_id = ? AND request_no = ?
                """, (json.dumps(analysis, ensure_ascii=False, allow_nan=False),
                      user_id, request_no))
                status = "saved" if updated.rowcount else "superseded"

            row = db.execute("""
                SELECT analysis_json FROM user_memory WHERE user_id = ?
            """, (user_id,)).fetchone()
            if row is None:
                raise ValueError("시작 기록이 없는 사용자입니다.")
        raw = row[0]
        return status, json.loads(raw) if raw is not None else None
