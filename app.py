import argparse
import re
from pathlib import Path
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_community.utilities import SQLDatabase
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError


APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "my_task.db"
CREATE_TASKS = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""
MAX_ATTEMPTS = 3


class SQLState(MessagesState):
    query: str
    result: str
    error: str
    attempts: int


def extract_sql(content):
    if not isinstance(content, str):
        raise ValueError("The model did not return SQL text.")
    sql = content.strip()
    fence = chr(96) * 3
    fenced = re.fullmatch(rf"{fence}(?:sql|sqlite)?\s*(.*?)\s*{fence}", sql, re.I | re.S)
    return fenced.group(1).strip() if fenced else sql


def build_agent(db_path=DB_PATH, model=None):
    load_dotenv(APP_DIR / ".env")
    engine = create_engine(URL.create("sqlite", database=str(db_path)))
    with engine.begin() as connection:
        connection.execute(text(CREATE_TASKS))
    db = SQLDatabase(engine, sample_rows_in_table_info=0)
    if model is None:
        model = ChatGroq(model="openai/gpt-oss-20b", temperature=0)
    schema = db.get_table_info()

    def generate_sql(state):
        instructions = (
            "You write SQLite SQL for a task database. Return one SQL statement only, "
            "without explanation or Markdown. Use the schema below. "
            "Use SELECT for questions. Change data only when the user explicitly asks.\n"
            + schema
        )
        messages = [SystemMessage(content=instructions), *state["messages"]]
        if state.get("error"):
            messages.append(HumanMessage(content=(
                f"The previous SQL failed: {state.get('query', '')}\n"
                f"SQLite error: {state['error']}\nReturn a corrected SQL statement only."
            )))
        response = model.invoke(messages)
        return {
            "query": extract_sql(response.content),
            "attempts": state.get("attempts", 0) + 1,
            "error": "",
        }

    def execute_sql(state):
        try:
            if not state["query"]:
                raise ValueError("The model returned an empty SQL statement.")
            result = db.run(state["query"])
            return {"result": result or "(No rows returned.)", "error": ""}
        except (SQLAlchemyError, ValueError) as error:
            return {"result": "", "error": str(error)}

    def next_step(state):
        if state.get("error") and state["attempts"] < MAX_ATTEMPTS:
            return "retry"
        return "answer"

    def answer(state):
        if state.get("error"):
            return {"messages": [AIMessage(
                content=f"Could not run the query after {MAX_ATTEMPTS} attempts. {state['error']}"
            )]}
        response = model.invoke([
            SystemMessage(content=(
                "Answer the user's question using the SQL result. "
                "Be concise and say when no matching tasks exist."
            )),
            *state["messages"],
            HumanMessage(content=f"SQL: {state['query']}\nResult: {state['result']}"),
        ])
        return {"messages": [response]}

    graph = StateGraph(SQLState)
    graph.add_node("generate_sql", generate_sql)
    graph.add_node("execute_sql", execute_sql)
    graph.add_node("answer", answer)
    graph.add_edge(START, "generate_sql")
    graph.add_edge("generate_sql", "execute_sql")
    graph.add_conditional_edges("execute_sql", next_step, {
        "retry": "generate_sql",
        "answer": "answer",
    })
    graph.add_edge("answer", END)
    return graph.compile(checkpointer=InMemorySaver()), db


def answer_question(agent, question, thread_id):
    result = agent.invoke(
        {"messages": [HumanMessage(content=question)], "attempts": 0, "error": ""},
        config={"configurable": {"thread_id": thread_id}},
    )
    return result["messages"][-1].content


def main():
    parser = argparse.ArgumentParser(description="Ask questions about my_task.db")
    parser.add_argument("question", nargs="*", help="Question to ask")
    parser.add_argument("--check", action="store_true", help="Check local setup without calling Groq")
    args = parser.parse_args()
    try:
        agent, db = build_agent()
    except (SQLAlchemyError, ValueError) as error:
        print(f"Setup error: {error}")
        return
    thread_id = str(uuid4())
    if args.check:
        print(f"Database: {DB_PATH}")
        print("Tables:", ", ".join(db.get_usable_table_names()))
        print("SQL agent ready.")
        return

    def ask(question):
        try:
            print("Agent:", answer_question(agent, question, thread_id))
        except Exception as error:
            print(f"Agent error: {error}")

    if args.question:
        ask(" ".join(args.question))
        return
    print("Task SQL agent. Type 'exit' to quit.")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() == "exit":
            break
        if question:
            ask(question)


def reset_chat():
    for key in ("sql_agent", "sql_thread_id", "chat_messages"):
        st.session_state.pop(key, None)


def run_streamlit():
    st.set_page_config(page_title="Task SQL assistant", page_icon="🤖")
    st.title("Task SQL assistant")
    st.caption("Ask questions about your tasks database.")

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []
    if "sql_thread_id" not in st.session_state:
        st.session_state.sql_thread_id = str(uuid4())

    with st.sidebar:
        st.header("Conversation")
        st.button("New chat", on_click=reset_chat, width="stretch")
        st.caption("Database: my_task.db")
        st.caption("Questions, schema, and query results are sent to Groq to generate answers.")
        st.markdown("**Example questions**")
        st.markdown("- How many tasks are pending?\n- Show completed tasks.\n- What is the latest task?")

    for message in st.session_state.chat_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("sql"):
                with st.expander("SQL query"):
                    st.code(message["sql"], language="sql")

    if question := st.chat_input("Ask about your tasks"):
        st.session_state.chat_messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            try:
                with st.spinner("Checking the database..."):
                    if "sql_agent" not in st.session_state:
                        agent, _ = build_agent()
                        st.session_state.sql_agent = agent
                    agent = st.session_state.sql_agent
                    thread_id = st.session_state.sql_thread_id
                    response = answer_question(agent, question, thread_id)
                    state = agent.get_state({"configurable": {"thread_id": thread_id}})
                    sql = state.values.get("query", "")
                st.markdown(response)
                if sql:
                    with st.expander("SQL query"):
                        st.code(sql, language="sql")
                st.session_state.chat_messages.append({
                    "role": "assistant", "content": response, "sql": sql
                })
            except Exception as error:
                st.error(f"Could not answer the question. {error}")


if __name__ == "__main__":
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    if get_script_run_ctx(suppress_warning=True) is not None:
        run_streamlit()
    else:
        main()
