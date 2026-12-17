import pandas as pd
import plotly.express as px
import streamlit as st

import agent
import database
import digests
import library

st.set_page_config(page_title="Lumen Analyst", page_icon="📊", layout="wide")
database.create_database()

PAL = ["#0F766E", "#E0A526", "#3B5BDB", "#D6456B", "#7C5CBF", "#2F9E44", "#F08C00", "#1098AD"]

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stApp, button, input, textarea { font-family: 'Manrope', sans-serif !important; }
.stApp { background: #F6F7F9; color: #1B2433; }
#MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
.block-container { padding: 2rem 2.5rem 6rem; max-width: 1240px; }
section[data-testid="stSidebar"] { background: #fff; border-right: 1px solid #E6E9EE; }
section[data-testid="stSidebar"] .block-container { padding: 1.6rem 1.1rem; }
.brand { display:flex; align-items:center; gap:.65rem; font-weight:800; font-size:1.25rem; letter-spacing:-.02em; margin-bottom:1.6rem; }
.brand .logo { width:34px; height:34px; border-radius:10px; background:#0F766E; color:#fff; display:grid; place-items:center; font-size:1.05rem; }
.side-label { font-size:.78rem; font-weight:600; color:#7A8496; margin:1.2rem 0 .35rem; }
div[role="radiogroup"] { gap:.2rem; }
div[role="radiogroup"] label { padding:.55rem .8rem; border-radius:10px; width:100%; cursor:pointer; transition: background .15s; }
div[role="radiogroup"] label:hover { background:#F1F4F7; }
div[role="radiogroup"] label:has(input:checked) { background:#E3F2F0; color:#0B5F58; font-weight:700; }
div[role="radiogroup"] label > div:first-child { display:none; }
h1 { font-weight:800 !important; letter-spacing:-.03em !important; font-size:1.9rem !important; margin-bottom:.2rem !important; }
.sub { color:#6B7587; margin-bottom:1.4rem; }
.kpi { background:#fff; border:1px solid #E6E9EE; border-radius:16px; padding:1.1rem 1.25rem; box-shadow:0 1px 3px rgba(20,33,61,.05); }
.kpi .l { color:#6B7587; font-size:.85rem; font-weight:600; }
.kpi .v { font-size:1.75rem; font-weight:800; letter-spacing:-.03em; margin:.2rem 0; }
.chip { display:inline-block; font-size:.78rem; font-weight:700; padding:.1rem .5rem; border-radius:99px; }
.up { background:#E4F5E9; color:#1E7B3A; } .down { background:#FDE8EC; color:#B42342; } .flat { background:#EEF1F5; color:#5B6678; }
.card { background:#fff; border:1px solid #E6E9EE; border-radius:16px; padding:1.1rem 1.3rem; box-shadow:0 1px 3px rgba(20,33,61,.05); margin-bottom:1rem; }
.answer { background:#fff; border:1px solid #E6E9EE; border-left:4px solid #0F766E; border-radius:14px; padding:1rem 1.2rem; margin-bottom:.8rem; line-height:1.6; }
.userq { background:#0F766E; color:#fff; border-radius:16px 16px 4px 16px; padding:.7rem 1rem; display:inline-block; max-width:80%; font-weight:500; }
.userrow { text-align:right; margin:1.2rem 0 .8rem; }
.empty { text-align:center; padding:2.2rem 0 1rem; } .empty h2 { font-size:1.6rem; font-weight:800; letter-spacing:-.02em; }
.stButton > button { border-radius:12px; border:1px solid #DCE1E8; background:#fff; color:#1B2433; font-weight:600; padding:.55rem .9rem; transition: all .15s; }
.stButton > button:hover { border-color:#0F766E; color:#0F766E; box-shadow:0 2px 8px rgba(15,118,110,.12); }
.stTabs [data-baseweb="tab-list"] { gap:.4rem; } .stTabs [aria-selected="true"] { color:#0F766E; }
[data-testid="stChatInput"] { border-radius:16px; border:1px solid #D5DBE3; box-shadow:0 4px 18px rgba(20,33,61,.08); }
[data-testid="stDataFrame"] { border:1px solid #E6E9EE; border-radius:12px; overflow:hidden; }
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------ helpers
def style_fig(fig, title=None):
    fig.update_layout(template="simple_white", colorway=PAL, title=dict(text=title, font=dict(size=15, family="Manrope")) if title else None,
                      font=dict(family="Manrope", color="#1B2433"), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      margin=dict(l=10, r=10, t=50 if title else 20, b=10), legend=dict(orientation="h", y=-0.2),
                      hoverlabel=dict(font_family="Manrope"))
    fig.update_xaxes(showgrid=False); fig.update_yaxes(gridcolor="#EDF0F4")
    return fig


def make_chart(df, plan):
    spec = plan.get("chart") or {}
    kind = spec.get("type", "table")
    if kind == "table" or len(df) < 2:
        return None
    cols = list(df.columns)
    x = spec.get("x") if spec.get("x") in cols else cols[0]
    ys = spec.get("y") if isinstance(spec.get("y"), list) else [spec.get("y")]
    ys = [c for c in ys if c in cols and c != x]
    if not ys:
        ys = [c for c in cols if c != x and pd.api.types.is_numeric_dtype(df[c])][:1]
    if not ys:
        return None
    color = spec.get("color") if spec.get("color") in cols else None
    title = plan.get("title")
    y = ys if len(ys) > 1 else ys[0]
    if kind == "pie" and len(df) <= 8:
        fig = px.pie(df, names=x, values=ys[0], hole=0.55)
    elif kind in ("line", "area"):
        fig = (px.area if kind == "area" else px.line)(df, x=x, y=y, color=color, markers=kind == "line")
    elif kind == "scatter":
        fig = px.scatter(df, x=x, y=ys[0], color=color, hover_data=cols)
    else:
        horizontal = df[x].nunique() > 7 and not pd.api.types.is_numeric_dtype(df[x])
        fig = px.bar(df, x=ys[0] if horizontal else x, y=x if horizontal else y, color=color,
                     orientation="h" if horizontal else "v", barmode="group")
        if horizontal:
            fig.update_yaxes(autorange="reversed")
    return style_fig(fig, title)


def kpi(label, value, delta=None):
    chip = ""
    if delta is not None:
        cls = "up" if delta > 0.5 else "down" if delta < -0.5 else "flat"
        chip = f'<span class="chip {cls}">{"▲" if delta > 0 else "▼"} {abs(delta):.1f}% vs prior month</span>'
    st.markdown(f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div>{chip}</div>', unsafe_allow_html=True)


def money(v):
    return f"${v/1e6:,.2f}M" if v >= 1e6 else f"${v/1e3:,.1f}K" if v >= 1e3 else f"${v:,.0f}"


def render_result(m, i):
    if m.get("error"):
        st.error(f"Something went wrong: {m['error']}")
        return
    if m.get("message"):
        st.markdown(f'<div class="answer">{m["message"]}</div>', unsafe_allow_html=True)
        return
    st.markdown(f'<div class="answer">{m["explanation"]}</div>', unsafe_allow_html=True)
    df, fig = m["df"], m["fig"]
    tabs = st.tabs((["Chart"] if fig else []) + ["Table", "SQL"])
    k = 0
    if fig:
        with tabs[0]:
            st.plotly_chart(fig, width="stretch", key=f"fig{i}")
        k = 1
    with tabs[k]:
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("Download CSV", df.to_csv(index=False), f"result_{i}.csv", "text/csv", key=f"dl{i}")
    with tabs[k + 1]:
        st.code(m["sql"], language="sql")
        st.caption(f"{len(df):,} rows · read-only execution")

    if st.button("☆ Save question", key=f"save{i}"):
        library.save_question(m["question"])
        st.toast("Saved to your library")

    if m["plan"].get("follow_ups"):
        cols = st.columns(len(m["plan"]["follow_ups"][:3]))
        for j, (c, q) in enumerate(zip(cols, m["plan"]["follow_ups"][:3])):
            if c.button(q, key=f"fu{i}{j}"):
                st.session_state.pending = q
                st.rerun()


# ------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown('<div class="brand"><div class="logo">◆</div>Lumen Analyst</div>', unsafe_allow_html=True)
    st.markdown('<div class="side-label">Workspace</div>', unsafe_allow_html=True)
    page = st.radio("nav", ["Ask your data", "Dashboard", "Saved questions", "Report digests", "Data explorer", "Audit log"],
                    key="nav", label_visibility="collapsed")
    st.markdown('<div class="side-label">Session</div>', unsafe_allow_html=True)
    if st.button("New conversation", width="stretch"):
        st.session_state.messages = []
        st.rerun()
    st.caption(f"Model: {agent.MODEL}")
    st.caption("Database: business.db (read-only)")

st.session_state.setdefault("messages", [])

# ------------------------------------------------------------ pages
if page == "Ask your data":
    st.title("Ask your data")
    st.markdown('<div class="sub">Ask in plain English. Follow-up questions remember the conversation.</div>', unsafe_allow_html=True)
    msgs = st.session_state.messages
    if not msgs:
        st.markdown('<div class="empty"><h2>What would you like to know?</h2></div>', unsafe_allow_html=True)
        starters = ["Show monthly revenue for 2026", "Which 10 customers bring the most revenue?",
                    "Compare revenue by region against target", "What is profit margin by product category?",
                    "Who are our top 5 sales reps this year?", "How many new customers signed up each quarter?"]
        for r in range(0, 6, 3):
            for c, q in zip(st.columns(3), starters[r:r + 3]):
                if c.button(q, key=f"s{q}", width="stretch"):
                    st.session_state.pending = q
                    st.rerun()
    for i, m in enumerate(msgs):
        if m["role"] == "user":
            st.markdown(f'<div class="userrow"><span class="userq">{m["content"]}</span></div>', unsafe_allow_html=True)
        else:
            render_result(m, i)

    q = st.chat_input("Ask a question about sales, customers, products, or teams…")
    q = st.session_state.pop("pending", None) or q
    if q:
        history = [{"question": a["question"], "sql": a["sql"]} for a in msgs if a["role"] == "assistant" and a.get("sql") and not a.get("error")]
        msgs.append({"role": "user", "content": q})
        with st.spinner("Writing SQL and analysing results…"):
            res = agent.analyze(q, history)
        res["fig"] = make_chart(res["df"], res["plan"]) if res["df"] is not None else None
        res["role"] = "assistant"
        msgs.append(res)
        st.rerun()

elif page == "Dashboard":
    st.title("Business overview")
    st.markdown('<div class="sub">Completed orders, all regions. Updated live from the database.</div>', unsafe_allow_html=True)
    rev = ("SUM(oi.quantity*oi.unit_price*(1-oi.discount))")
    monthly = agent.run_query(f"SELECT strftime('%Y-%m',o.order_date) AS month, {rev} AS revenue, COUNT(DISTINCT o.order_id) AS orders "
                              "FROM orders o JOIN order_items oi USING(order_id) WHERE o.status='Completed' GROUP BY 1 ORDER BY 1")
    full = monthly.iloc[:-1]
    mom = (full.revenue.iloc[-1] / full.revenue.iloc[-2] - 1) * 100
    mom_o = (full.orders.iloc[-1] / full.orders.iloc[-2] - 1) * 100
    cust = agent.run_query("SELECT COUNT(*) n FROM customers").n[0]
    c1, c2, c3, c4 = st.columns(4)
    with c1: kpi("Total revenue", money(monthly.revenue.sum()), mom)
    with c2: kpi("Completed orders", f"{monthly.orders.sum():,}", mom_o)
    with c3: kpi("Average order value", money(monthly.revenue.sum() / monthly.orders.sum()))
    with c4: kpi("Customers", f"{cust:,}")
    st.write("")
    by_region = agent.run_query(f"SELECT r.name AS region, ROUND({rev}) AS revenue FROM orders o JOIN order_items oi USING(order_id) "
                                "JOIN customers c USING(customer_id) JOIN regions r ON r.region_id=c.region_id WHERE o.status='Completed' GROUP BY 1 ORDER BY 2 DESC")
    by_cat = agent.run_query(f"SELECT p.category, ROUND({rev}) AS revenue FROM orders o JOIN order_items oi USING(order_id) "
                             "JOIN products p USING(product_id) WHERE o.status='Completed' GROUP BY 1 ORDER BY 2 DESC")
    top = agent.run_query(f"SELECT c.company AS Customer, c.segment AS Segment, ROUND({rev}) AS Revenue FROM orders o JOIN order_items oi USING(order_id) "
                          "JOIN customers c USING(customer_id) WHERE o.status='Completed' GROUP BY c.customer_id ORDER BY 3 DESC LIMIT 8")
    a, b = st.columns([3, 2])
    with a:
        st.plotly_chart(style_fig(px.area(monthly, x="month", y="revenue"), "Monthly revenue"), width="stretch")
    with b:
        st.plotly_chart(style_fig(px.pie(by_cat, names="category", values="revenue", hole=0.6), "Revenue by category"), width="stretch")
    a, b = st.columns([2, 3])
    with a:
        st.plotly_chart(style_fig(px.bar(by_region, x="revenue", y="region", orientation="h").update_yaxes(autorange="reversed"), "Revenue by region"), width="stretch")
    with b:
        st.markdown("**Top customers**")
        st.dataframe(top, width="stretch", hide_index=True)

elif page == "Data explorer":
    st.title("Data explorer")
    st.markdown('<div class="sub">Tables the agent can query.</div>', unsafe_allow_html=True)
    for t, info in agent.get_schema(with_samples=False).items():
        with st.expander(f"{t} · {info['rows']:,} rows"):
            st.caption(", ".join(f"{c['name']} ({c['type']})" for c in info["columns"]))
            st.dataframe(agent.run_query(f"SELECT * FROM {t} LIMIT 10"), width="stretch", hide_index=True)

elif page == "Saved questions":
    library.render()

elif page == "Report digests":
    digests.render()

else:
    st.title("Audit log")
    st.markdown('<div class="sub">Every question, generated query, and outcome.</div>', unsafe_allow_html=True)
    log = agent.read_audit()
    if log.empty:
        st.info("No queries yet. Ask a question to start the log.")
    else:
        c1, c2, c3 = st.columns(3)
        with c1: kpi("Total queries", f"{len(log):,}")
        with c2: kpi("Success rate", f"{(log.status == 'success').mean() * 100:.0f}%")
        with c3: kpi("Avg latency", f"{log.latency_ms.mean() / 1000:.1f}s")
        st.write("")
        st.dataframe(log, width="stretch", hide_index=True)
        st.download_button("Download audit log (CSV)", log.to_csv(index=False), "audit_log.csv", "text/csv")
