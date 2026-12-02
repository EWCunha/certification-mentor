import os
from base64 import b64decode
from contextlib import asynccontextmanager
from dataclasses import dataclass
from json import dumps
from logging import basicConfig, getLogger
from string import ascii_uppercase
from typing import Any, Optional
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from toyaikit.tools import Tools
from fastapi_clerk_auth import (
    ClerkConfig,
    ClerkHTTPBearer,
    HTTPAuthorizationCredentials,
)

from agent.agent import Agent
from certification_mentor.sessions import (
    apply_snapshot,
    claim_session,
    delete_session,
    log_exam,
    release_session,
    save_session,
    snapshot,
    answers_used,
    take_free_answer,
    FREE_ANSWER_LIMIT,
)
from config.config import CONFIG
from helper.helpers import parse_log_level
from helper.utils import get_rag
from state.state import State

load_dotenv()
logger = getLogger("exam-api")

FREE_LIMIT_MESSAGE = (
    "The free plan includes 5 questions. Subscribe to regular to continue."
)


class ChoiceOut(BaseModel):
    letter: str
    text: str


class QuestionOut(BaseModel):
    number: int
    stem: str
    choices: list[ChoiceOut]


class FeedbackOut(BaseModel):
    correct: bool
    correct_answer: str
    reason: str


class ExamOut(BaseModel):
    session_id: str
    messages: list[str]
    ended: bool
    stats: Optional[dict[str, Any]] = None
    question: Optional[QuestionOut] = None
    feedback: Optional[FeedbackOut] = None


class AnswerIn(BaseModel):
    session_id: str
    letter: str


class SessionIn(BaseModel):
    session_id: str


@dataclass
class ExamSession:
    agent: Agent
    state: State
    tools: list


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_dotenv()
    basicConfig(level=parse_log_level(CONFIG.get("logging").get("level")))
    logger.info("Exam API ready")
    yield


def _allowed_origins() -> list[str]:
    raw = os.environ.get("ALLOWED_ORIGIN", "*").strip()
    if raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_clerk_guard: Optional[ClerkHTTPBearer] = None


def _clerk_frontend_api(key: str) -> str:
    marker = key.find("_", 3)
    if not key.startswith("pk_") or marker < 0:
        return ""

    encoded = key[marker + 1 :]
    padding = "=" * (-len(encoded) % 4)
    return b64decode(encoded + padding).decode().removesuffix("$")


def jwks_url() -> str:
    configured = os.getenv("CLERK_JWKS_URL")
    if configured:
        return configured

    host = _clerk_frontend_api(os.getenv("CLERK_PUBLISHABLE_KEY") or "")
    if not host:
        raise HTTPException(
            status_code=503,
            detail="Set CLERK_JWKS_URL or CLERK_PUBLISHABLE_KEY.",
        )

    return f"https://{host}/.well-known/jwks.json"


def _guard() -> ClerkHTTPBearer:
    global _clerk_guard
    if _clerk_guard is None:
        _clerk_guard = ClerkHTTPBearer(ClerkConfig(jwks_url=jwks_url()))

    return _clerk_guard


async def require_user(request: Request) -> HTTPAuthorizationCredentials:
    creds = await _guard()(request)
    if creds is None or not creds.decoded or not creds.decoded.get("sub"):
        raise HTTPException(status_code=401, detail="Sign in to continue.")

    return creds


def _close_rag(rag) -> None:
    conn = getattr(rag, "conn", None)
    if conn is not None and not conn.closed:
        conn.close()


def _bind_log(agent: Agent, user_id: str) -> None:
    agent._log_enabled = False

    def write(message: str) -> None:
        log_exam(agent._session_id, user_id, message)

    agent._log = write


def _new_exam(rag, user_id: str) -> ExamSession:
    state = State(rag)
    tools_for_state = Tools()
    tools_for_state.add_tools(state)
    agent = Agent(rag, tools=tools_for_state)
    agent._session_id = str(uuid4())
    _bind_log(agent, user_id)
    return ExamSession(agent=agent, state=state, tools=agent._tools())


def _restore(
    rag, payload: dict[str, Any], session_id: str, user_id: str
) -> ExamSession:
    state = State(rag)
    history = apply_snapshot(state, payload)
    tools_for_state = Tools()
    tools_for_state.add_tools(state)
    agent = Agent(rag, tools=tools_for_state)
    agent._session_id = session_id
    agent.message_history = history
    _bind_log(agent, user_id)
    return ExamSession(agent=agent, state=state, tools=agent._tools())


def _collect_until_question(exam: ExamSession) -> list[str]:
    messages = []
    for _ in range(5):
        question = exam.state.last_question()
        if question is not None and not question.answered():
            break

        if (
            question is not None
            and exam.state.last_question_number()
            >= exam.agent._total_amount_of_questions
        ):
            break

        messages.extend(exam.agent._to_llm(exam.tools, logger))
    return messages


def _finish_if_complete(exam: ExamSession) -> list[str]:
    question = exam.state.last_question()
    if question is None or not question.answered():
        return []

    if exam.state.last_question_number() < exam.agent._total_amount_of_questions:
        return []

    stats = exam.state.exam_stats()
    exam.agent._add_user_message(
        exam.agent._parse_stats_message(stats, exam.state.questions)
    )
    messages = exam.agent._to_llm(exam.tools, logger)
    exam.state.end_exam()
    exam.agent._log_message(f"Exam ended. Stats: {stats}")
    return messages


def _question_out(exam: ExamSession) -> Optional[QuestionOut]:
    if exam.state.is_exam_ended():
        return None

    question = exam.state.last_question()
    if question is None or question.answered():
        return None

    return QuestionOut(
        number=question.number,
        stem=question.stem,
        choices=[
            ChoiceOut(letter=ascii_uppercase[i], text=choice)
            for i, choice in enumerate(question.choices)
        ],
    )


def _exam_out(
    session_id: str,
    exam: ExamSession,
    messages: list[str],
    feedback: Optional[FeedbackOut] = None,
) -> ExamOut:
    return ExamOut(
        session_id=session_id,
        messages=messages,
        ended=exam.state.is_exam_ended(),
        stats=exam.state.exam_stats() if exam.state.is_exam_ended() else None,
        question=_question_out(exam),
        feedback=feedback,
    )


def _require_owner(payload: dict[str, Any], user_id: str) -> None:
    if payload.get("user_id") != user_id:
        raise HTTPException(status_code=404, detail="Exam session not found.")


def _claim(session_id: str) -> dict[str, Any]:
    claimed = claim_session(session_id)
    if claimed is None:
        raise HTTPException(status_code=404, detail="Exam session not found.")

    if claimed.get("busy"):
        raise HTTPException(status_code=409, detail="Exam request already in progress.")

    return claimed


def _has_regular_plan(claims: dict[str, Any]) -> bool:
    pla = claims.get("pla") or ""
    if isinstance(pla, list):
        pla = ",".join(str(item) for item in pla)

    return "u:regular" in str(pla).split(",")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/exam/start", response_model=ExamOut)
def start_exam(
    creds: HTTPAuthorizationCredentials = Depends(require_user),
) -> ExamOut:
    user_id = creds.decoded["sub"]
    if (
        not _has_regular_plan(creds.decoded)
        and answers_used(user_id) >= FREE_ANSWER_LIMIT
    ):
        raise HTTPException(status_code=403, detail=FREE_LIMIT_MESSAGE)

    rag = get_rag("vector_db", logger)
    try:
        exam = _new_exam(rag, creds.decoded["sub"])
        exam.agent._add_user_message("start")
        exam.agent._log_message("User message: start")
        messages = _collect_until_question(exam)
        save_session(
            exam.agent._session_id,
            snapshot(exam.agent.message_history, exam.state, creds.decoded["sub"]),
        )
        return _exam_out(exam.agent._session_id, exam, messages)
    finally:
        _close_rag(rag)


@app.post("/exam/answer", response_model=ExamOut)
def answer_exam(
    body: AnswerIn,
    creds: HTTPAuthorizationCredentials = Depends(require_user),
) -> ExamOut:
    rag = get_rag("vector_db", logger)
    claimed = False
    try:
        payload = _claim(body.session_id)
        claimed = True
        _require_owner(payload, creds.decoded["sub"])
        exam = _restore(rag, payload, body.session_id, creds.decoded["sub"])
        letter = body.letter.strip().upper()
        if exam.state.is_exam_ended():
            raise HTTPException(status_code=409, detail="Exam already ended.")

        question = exam.state.last_question()
        if question is None or question.answered():
            raise HTTPException(status_code=409, detail="No open question.")

        if len(letter) != 1 or letter not in ascii_uppercase:
            raise HTTPException(status_code=400, detail="Invalid letter.")

        if ascii_uppercase.index(letter) >= len(question.choices):
            raise HTTPException(status_code=400, detail="Invalid letter.")

        user_id = creds.decoded["sub"]
        at_cap = False
        if not _has_regular_plan(creds.decoded):
            used = take_free_answer(user_id)
            if used is None:
                raise HTTPException(status_code=403, detail=FREE_LIMIT_MESSAGE)

            at_cap = used >= FREE_ANSWER_LIMIT

        correct, is_valid = exam.state.add_answer(question.number, letter)
        if not is_valid:
            raise HTTPException(status_code=400, detail="Invalid letter.")

        exam.agent._log_message(f"User answer: {letter}. Correct: {correct}")
        exam.agent._add_user_message(
            dumps({"user_answer": letter, "is_correct": correct})
        )
        messages = []
        if at_cap:
            exam.state.end_exam()
            if correct:
                messages.append("CORRECT")

            messages.append(FREE_LIMIT_MESSAGE)
        else:
            if correct:
                messages.append("CORRECT\n\nGenerating next question...")

            messages.extend(_collect_until_question(exam))
            finished = _finish_if_complete(exam)
            if finished:
                messages = finished

        feedback = None
        if not correct:
            feedback = FeedbackOut(
                correct=False,
                correct_answer=question.correct_answer_str(),
                reason=question.reason,
            )

        if exam.state.is_exam_ended():
            delete_session(body.session_id)
        else:
            save_session(
                body.session_id,
                snapshot(
                    exam.agent.message_history,
                    exam.state,
                    creds.decoded["sub"],
                ),
            )

        claimed = False
        return _exam_out(body.session_id, exam, messages, feedback)
    except Exception:
        if claimed:
            release_session(body.session_id)

        raise
    finally:
        _close_rag(rag)


@app.post("/exam/end", response_model=ExamOut)
def end_exam(
    body: SessionIn,
    creds: HTTPAuthorizationCredentials = Depends(require_user),
) -> ExamOut:
    rag = get_rag("vector_db", logger)
    claimed = False
    try:
        payload = _claim(body.session_id)
        claimed = True
        _require_owner(payload, creds.decoded["sub"])
        exam = _restore(rag, payload, body.session_id, creds.decoded["sub"])
        if exam.state.is_exam_ended():
            raise HTTPException(status_code=409, detail="Exam already ended.")

        exam.agent._log_message("User input: end")
        stats = exam.state.exam_stats()
        exam.agent._add_user_message(
            exam.agent._parse_stats_message(stats, exam.state.questions)
        )
        messages = exam.agent._to_llm(exam.tools, logger)
        exam.state.end_exam()
        exam.agent._log_message(f"Exam ended. Stats: {stats}")
        delete_session(body.session_id)
        claimed = False
        return _exam_out(body.session_id, exam, messages)
    except Exception:
        if claimed:
            release_session(body.session_id)

        raise
    finally:
        _close_rag(rag)


def main() -> None:
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
