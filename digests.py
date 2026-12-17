"""Scheduled report digests (SIMULATED: digests are generated and stored, no email is sent)."""
import json
from datetime import datetime

import streamlit as st

import agent
import library

NEXT_RUN = {"Daily": "tomorrow 09:00", "Weekly": "next Monday 09:00", "Monthly": "1st of next month 09:00"}


def _money(v):
    return f"${v/1e6:,.2f}M" if v >= 1e6 else f"${v/1e3:,.1f}K"


def build_digest(name: str, questions: list) -> str:
    rev = "SUM(oi.quantity*oi.unit_price*(1-oi.discount))"
    m = agent.run_query(f"SELECT strftime('%Y-%m',o.order_date) AS month, {rev} AS revenue, COUNT(DISTINCT o.order_id) AS orders "
                        "FROM orders o JOIN order_items oi USING(order_id) WHERE o.status='Completed' GROUP BY 1 ORDER BY 1").iloc[:-1]
    last, prev = m.iloc[-1], m.iloc[-2]
    delta = (last.revenue / prev.revenue - 1) * 100
    html = [f"<h3>{name}</h3><p style='color:#6B7587'>Generated {datetime.now():%d %b %Y, %H:%M} · simulated delivery</p>",
            f"<p><b>{last.month}</b>: revenue <b>{_money(last.revenue)}</b> "
            f"({'▲' if delta >= 0 else '▼'} {abs(delta):.1f}% vs {prev.month}), <b>{int(last.orders):,}</b> completed orders.</p><hr>"]
    for q in questions:
        res = agent.analyze(q, [])
        html.append(f"<h4>{q}</h4>")
        if res["error"] or res["df"] is None:
            html.append(f"<p style='color:#B42342'>Could not run: {res['error'] or res['message']}</p>")
            continue
        html.append(f"<p>{res['explanation']}</p>" + res["df"].head(5).to_html(index=False, border=0, classes="digest"))
    return "".join(html)


def render():
    st.title("Report digests")
    st.markdown('<div class="sub">Schedule recurring summaries of saved questions. Delivery is simulated: digests are generated and stored here, no email is sent.</div>', unsafe_allow_html=True)
    saved = {q: n for _, n, q, *_ in library.list_questions()}
    with st.expander("➕ New digest schedule", expanded=False):
        with st.form("new_sched", clear_on_submit=True):
            name = st.text_input("Digest name", "Weekly leadership digest")
            c1, c2 = st.columns(2)
            freq = c1.selectbox("Frequency", list(NEXT_RUN))
            to = c2.text_input("Recipients", "team@company.com")
            qs = st.multiselect("Questions to include", list(saved), default=list(saved)[:2], format_func=lambda q: saved[q])
            if st.form_submit_button("Create schedule") and qs:
                c = library.con()
                c.execute("INSERT INTO schedules (name,frequency,recipients,questions,created_at) VALUES (?,?,?,?,?)",
                          (name, freq, to, json.dumps(qs), datetime.now().strftime("%Y-%m-%d %H:%M")))
                c.commit(); c.close(); st.rerun()
    c = library.con()
    scheds = c.execute("SELECT id,name,frequency,recipients,questions FROM schedules ORDER BY id DESC").fetchall()
    if not scheds:
        st.info("No schedules yet. Create one above.")
    for sid, name, freq, to, qs in scheds:
        qs = json.loads(qs)
        st.markdown(f'<div class="card"><b>{name}</b> <span class="chip flat">{freq}</span><br>'
                    f'<span style="color:#6B7587">To {to} · {len(qs)} questions · next run {NEXT_RUN[freq]} (simulated)</span></div>', unsafe_allow_html=True)
        a, b, _ = st.columns([2, 1, 6])
        if a.button("Run now (simulate send)", key=f"rn{sid}"):
            with st.spinner("Building digest…"):
                html = build_digest(name, qs)
            c.execute("INSERT INTO digest_runs (schedule_id,ts,html) VALUES (?,?,?)", (sid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), html))
            c.commit()
            st.success(f"Digest generated and 'sent' to {to} (simulated).")
        if b.button("Delete", key=f"ds{sid}"):
            c.execute("DELETE FROM schedules WHERE id=?", (sid,)); c.commit(); st.rerun()
        last = c.execute("SELECT ts,html FROM digest_runs WHERE schedule_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
        if last:
            with st.expander(f"Latest digest · {last[0]}"):
                st.markdown(f'<div class="card">{last[1]}</div>', unsafe_allow_html=True)
                st.download_button("Download as HTML", last[1], f"digest_{sid}.html", "text/html", key=f"dh{sid}")
    c.close()