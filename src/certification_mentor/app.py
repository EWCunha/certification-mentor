import streamlit as st
from json import dumps
from uuid import uuid4
from string import ascii_uppercase
from logging import getLogger, basicConfig
from dotenv import load_dotenv
from toyaikit.tools import Tools
from agent.agent import Agent
from state.state import State
from ingestion.ingestion import ingest
from monitoring.database import create_database
from config.config import CONFIG
from helper.helpers import parse_log_level
from helper.utils import get_rag

load_dotenv()
logger = getLogger("exam")


@st.cache_resource
def load_rag():
    basicConfig(level=parse_log_level(CONFIG.get("logging").get("level")))
    documents = ingest()
    create_database()
    return get_rag(
        CONFIG.get("ingestion").get("memory").get("type"),
        logger,
        documents=documents,
    )


def get_exam():
    if "agent" not in st.session_state:
        rag = load_rag()
        state = State(rag)
        tools = Tools()
        tools.add_tools(state)
        agent = Agent(rag, tools=tools)
        agent._session_id = str(uuid4())
        st.session_state.agent = agent
        st.session_state.state = state
        st.session_state.started = False
        st.session_state.messages = []
    return st.session_state.agent, st.session_state.state


agent, state = get_exam()
tools = agent._tools()


def collect_until_question():
    messages = []
    for _ in range(5):
        question = state.last_question()
        if question is not None and not question.answered():
            break
        if (
            question is not None
            and state.last_question_number() >= agent._total_amount_of_questions
        ):
            break
        messages.extend(agent._to_llm(tools, logger))
    return messages


if not st.session_state.started:
    with st.spinner("Generating the first question..."):
        agent._add_user_message("start")
        agent._log_message("User message: start")
        st.session_state.messages = collect_until_question()
        st.session_state.started = True

for text in st.session_state.messages:
    st.text(text)

if state.is_exam_ended():
    st.write(state.exam_stats())
    st.stop()

question = state.last_question()
if question is None or question.answered():
    if (
        question is not None
        and state.last_question_number() >= agent._total_amount_of_questions
    ):
        stats = state.exam_stats()
        agent._add_user_message(agent._parse_stats_message(stats, state.questions))
        st.session_state.messages = agent._to_llm(tools, logger)
        state.end_exam()
        agent._log_message(f"Exam ended. Stats: {stats}")
        st.rerun()
    st.stop()

st.subheader(f"{question.number}. {question.stem}")
labels = [
    f"{ascii_uppercase[i]}. {choice}" for i, choice in enumerate(question.choices)
]
selected = st.radio(
    "Answer",
    labels,
    index=None,
    key=f"question-{question.number}",
)

if st.button("End exam"):
    agent._log_message("User input: end")
    stats = state.exam_stats()
    agent._add_user_message(agent._parse_stats_message(stats, state.questions))
    st.session_state.messages = agent._to_llm(tools, logger)
    state.end_exam()
    st.rerun()

if st.button("Submit"):
    if selected is None:
        st.error("Choose a letter.")
    else:
        letter = selected[0]
        correct, is_valid = state.add_answer(question.number, letter)
        if not is_valid:
            st.error("Invalid letter.")
        else:
            agent._log_message(f"User answer: {letter}. Correct: {correct}")
            agent._add_user_message(
                dumps({"user_answer": letter, "is_correct": correct})
            )
            notes = []
            if correct:
                notes.append("CORRECT\n\nGenerating next question...")
            with st.spinner("Generating the next question..."):
                notes.extend(collect_until_question())
            if not correct and question.reason:
                notes.insert(
                    0,
                    f"Correct answer is: {question.correct_answer_str()}.\nWhy given answer is incorrect: {question.reason}\n",
                )
            st.session_state.messages = notes
            st.rerun()
