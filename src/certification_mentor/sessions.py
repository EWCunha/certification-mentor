from json import loads
from logging import getLogger
from typing import Any, Optional

from psycopg import connect
from psycopg.types.json import Jsonb

from helper.helpers import db_connection_string
from state.state import Question, State

FREE_ANSWER_LIMIT = 5


def message_item(item: Any) -> Any:
    from agent.rag_helper import api_input_item

    return api_input_item(item)


def snapshot(message_history: list, state: State, user_id: str) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "message_history": [message_item(item) for item in message_history],
        "questions": [
            {
                "number": question.number,
                "category": question.category,
                "stem": question.stem,
                "choices": question.choices,
                "correct_answer": question.correct_answer,
                "explanation": question.explanation,
                "given_answer": question.given_answer,
                "reason": question.reason,
            }
            for question in state.questions
        ],
        "count_per_category": state.count_per_category,
        "next_question_number": state._next_question_number,
        "exam_ended": state.is_exam_ended(),
    }


def apply_snapshot(state: State, payload: dict[str, Any]) -> list:
    state.questions = [
        Question(
            number=question["number"],
            category=question["category"],
            stem=question["stem"],
            choices=question["choices"],
            correct_answer=question["correct_answer"],
            explanation=question["explanation"],
            given_answer=question["given_answer"],
            reason=question["reason"],
        )
        for question in payload["questions"]
    ]
    state.count_per_category = payload["count_per_category"]
    state._next_question_number = payload["next_question_number"]
    state._exam_ended = payload["exam_ended"]
    return payload["message_history"]


def _payload(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return loads(value)

    return value


_logs_ready = False


def log_exam(session_id: str, user_id: str, message: str) -> None:
    global _logs_ready
    try:
        with connect(db_connection_string()) as conn:
            if not _logs_ready:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS logs (
                        id BIGSERIAL PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        user_id TEXT,
                        timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        message TEXT NOT NULL
                    )
                    """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS logs_session_id_idx
                    ON logs (session_id)
                    """)

            conn.execute(
                """
                INSERT INTO logs (session_id, user_id, message)
                VALUES (%s, %s, %s)
                """,
                (session_id, user_id, message),
            )
        _logs_ready = True
    except Exception:
        getLogger(__name__).warning("Could not write exam log", exc_info=True)


def ensure_sessions_table() -> None:
    with connect(db_connection_string()) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS exam_sessions (
                id TEXT PRIMARY KEY,
                payload JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                locked_at TIMESTAMPTZ
            )
            """)


def save_session(session_id: str, payload: dict[str, Any]) -> None:
    ensure_sessions_table()
    with connect(db_connection_string()) as conn:
        conn.execute(
            """
            INSERT INTO exam_sessions (id, payload, locked_at)
            VALUES (%s, %s, NULL)
            ON CONFLICT (id) DO UPDATE
            SET payload = EXCLUDED.payload,
                updated_at = NOW(),
                locked_at = NULL
            """,
            (session_id, Jsonb(payload)),
        )


def claim_session(session_id: str) -> Optional[dict[str, Any]]:
    """Return the payload when this request owns the session.

    None means the session is missing or another request still holds it.
    """

    ensure_sessions_table()
    with connect(db_connection_string()) as conn:
        row = conn.execute(
            """
            UPDATE exam_sessions
            SET locked_at = NOW()
            WHERE id = %s
              AND (locked_at IS NULL OR locked_at < NOW() - INTERVAL '5 minutes')
            RETURNING payload
            """,
            (session_id,),
        ).fetchone()
        if row is not None:
            return _payload(row[0])

        exists = conn.execute(
            "SELECT 1 FROM exam_sessions WHERE id = %s",
            (session_id,),
        ).fetchone()

    if exists is None:
        return None

    return {"busy": True}


def release_session(session_id: str) -> None:
    with connect(db_connection_string()) as conn:
        conn.execute(
            "UPDATE exam_sessions SET locked_at = NULL WHERE id = %s",
            (session_id,),
        )


def delete_session(session_id: str) -> None:
    with connect(db_connection_string()) as conn:
        conn.execute("DELETE FROM exam_sessions WHERE id = %s", (session_id,))


def _ensure_usage_table(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS question_usage (
            user_id TEXT PRIMARY KEY,
            answered_count INTEGER NOT NULL
        )
        """)


def answers_used(user_id: str) -> int:
    with connect(db_connection_string()) as conn:
        _ensure_usage_table(conn)
        row = conn.execute(
            "SELECT answered_count FROM question_usage WHERE user_id = %s",
            (user_id,),
        ).fetchone()

    return int(row[0]) if row else 0


def take_free_answer(user_id: str) -> Optional[int]:
    """Count one free answer. None means the five answers are already used."""

    with connect(db_connection_string()) as conn:
        _ensure_usage_table(conn)
        row = conn.execute(
            """
            INSERT INTO question_usage (user_id, answered_count)
            VALUES (%s, 1)
            ON CONFLICT (user_id) DO UPDATE
            SET answered_count = question_usage.answered_count + 1
            WHERE question_usage.answered_count < %s
            RETURNING answered_count
            """,
            (user_id, FREE_ANSWER_LIMIT),
        ).fetchone()

    return int(row[0]) if row else None
