"""Saved questions library (stored in app_data.db) + the page that shows it."""
import os, sqlite3
from datetime import datetime

import streamlit as st

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_data.db")
DEFAULTS = [
    ("Monthly revenue trend", "Show monthly revenue for 2026"),
    ("Top customers", "Which 10 customers bring the most revenue?"),
    ("Regional performance", "Compare revenue by region"),
    ("Category margins", "What is the profit margin by product category?"),
    ("Sales leaderboard", "Who are our top 5 sales reps by revenue?"),
]


def con():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS saved_questions (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, question TEXT UNIQUE,
                                                created_at TEXT, runs INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, frequency TEXT, recipients TEXT,
                                          questions TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS digest_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, schedule_id INTEGER, ts TEXT, html TEXT);
    """)
    if c.execute("SELECT COUNT(*) FROM saved_questions").fetchone()[0] == 0:
        c.executemany("INSERT INTO saved_questions (name,question,created_at) VALUES (?,?,?)",
                      [(n, q, datetime.now().strftime("%Y-%m-%d %H:%M")) for n, q in DEFAULTS])
        c.commit()
    return c


def save_question(question: str, name: str = None):
    c = con()
    c.execute("INSERT OR IGNORE INTO saved_questions (name,question,created_at) VALUES (?,?,?)",
              (name or question[:40], question, datetime.now().strftime("%Y-%m-%d %H:%M")))
    c.commit(); c.close()


def list_questions():
    c = con()
    rows = c.execute("SELECT id,name,question,runs,created_at FROM saved_questions ORDER BY id DESC").fetchall()
    c.close()
    return rows


def delete_question(qid: int):
    c = con(); c.execute("DELETE FROM saved_questions WHERE id=?", (qid,)); c.commit(); c.close()


def _run(qid, question):
    c = con(); c.execute("UPDATE saved_questions SET runs=runs+1 WHERE id=?", (qid,)); c.commit(); c.close()
    st.session_state.pending = question
    st.session_state.nav = "Ask your data"


def render():
    st.title("Saved questions")
    st.markdown('<div class="sub">Your team\'s reusable questions. Click Run to answer one instantly.</div>', unsafe_allow_html=True)
    with st.expander("➕ Add a question"):
        with st.form("add_q", clear_on_submit=True):
            name = st.text_input("Name", placeholder="e.g. Weekly revenue check")
            question = st.text_input("Question", placeholder="e.g. Show revenue by week for the last 8 weeks")
            if st.form_submit_button("Save") and question.strip():
                save_question(question.strip(), name.strip() or None)
                st.rerun()
    for qid, name, question, runs, created in list_questions():
        st.markdown(f'<div class="card"><b>{name}</b><br><span style="color:#6B7587">{question}</span><br>'
                    f'<span style="color:#9AA3B2;font-size:.8rem">Saved {created} · run {runs}×</span></div>', unsafe_allow_html=True)
        c1, c2, _ = st.columns([1, 1, 8])
        c1.button("Run", key=f"run{qid}", on_click=_run, args=(qid, question))
        if c2.button("Delete", key=f"del{qid}"):
            delete_question(qid); st.rerun()