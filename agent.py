"""AI agent: question -> SQL -> safe execution -> explanation, with audit logging."""
import json, os, re, sqlite3, time
from datetime import datetime

import pandas as pd
from dotenv import load_dotenv
from openai import AuthenticationError, BadRequestError, NotFoundError, OpenAI, PermissionDeniedError

import database

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'), override=True)

def _read_key() -> str:
    key = os.getenv("GROQ_API_KEY") or os.getenv("XAI_API_KEY") or ""
    return key.strip().strip('"').strip("'")


API_KEY = _read_key()
PROVIDER = "groq" if API_KEY.startswith("gsk_") else "xai"
BASE_URL = {"groq": "https://api.groq.com/openai/v1", "xai": "https://api.x.ai/v1"}[PROVIDER]
DEFAULT_MODEL = {"groq": "openai/gpt-oss-120b", "xai": "grok-4-1-fast-non-reasoning"}[PROVIDER]
FALLBACK_MODELS = {"groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
                   "xai": ["grok-4-1-fast-non-reasoning", "grok-4-fast-non-reasoning", "grok-3-mini"]}[PROVIDER]
MODEL = os.getenv("LLM_MODEL") or os.getenv("XAI_MODEL") or DEFAULT_MODEL
AUDIT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit.db")
MAX_ROWS = 1000
QUERY_TIMEOUT = 8  # seconds

# ---------------------------------------------------------------- safe SQL
class SafetyError(ValueError):
    """Raised when a query or request violates the read-only policy."""


FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex|truncate|grant)\b", re.I)


def validate_sql(sql: str) -> str:
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise SafetyError("No SQL was generated.")
    if ";" in sql:
        raise SafetyError("Only a single statement is allowed.")
    if "--" in sql or "/*" in sql:
        raise SafetyError("SQL comments are not allowed.")
    if not re.match(r"^(select|with)\b", sql, re.I):
        raise SafetyError("Only SELECT queries are allowed.")
    if FORBIDDEN.search(sql):
        raise SafetyError("Query contains a blocked keyword. This app is read-only.")
    return sql


def _authorizer(action, *_):
    # Defense in depth: allow only SELECT, column reads, functions, recursive CTEs.
    return 0 if action in (21, 20, 31, 33) else 1


def run_query(sql: str) -> pd.DataFrame:
    sql = validate_sql(sql)
    database.create_database()
    con = sqlite3.connect(f"file:{database.DB_PATH}?mode=ro", uri=True)
    con.set_authorizer(_authorizer)
    deadline = time.time() + QUERY_TIMEOUT
    con.set_progress_handler(lambda: 1 if time.time() > deadline else 0, 10000)  # abort long queries
    try:
        return pd.read_sql_query(f"SELECT * FROM ({sql}) LIMIT {MAX_ROWS}", con)
    except Exception as e:
        if "interrupt" in str(e).lower():
            raise TimeoutError(f"Query stopped: it ran longer than the {QUERY_TIMEOUT}s limit. Try a narrower question.")
        raise
    finally:
        con.close()


# ---------------------------------------------------------------- schema
def get_schema(with_samples: bool = True) -> dict:
    database.create_database()
    con = sqlite3.connect(f"file:{database.DB_PATH}?mode=ro", uri=True)
    out = {}
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        cols = []
        for _, col, ctype, *_ in con.execute(f"PRAGMA table_info({name})"):
            sample = None
            if with_samples and ctype == "TEXT":
                vals = [r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM {name} LIMIT 13")]
                if len(vals) <= 12 and col not in ("name", "company"):
                    sample = vals
            cols.append({"name": col, "type": ctype, "values": sample})
        out[name] = {"columns": cols, "rows": con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]}
    con.close()
    return out


def schema_text() -> str:
    lines = []
    for t, info in get_schema().items():
        cols = ", ".join(
            f"{c['name']} {c['type']}" + (f" (values: {', '.join(map(str, c['values']))})" if c["values"] else "")
            for c in info["columns"])
        lines.append(f"- {t}({cols})")
    return "\n".join(lines)


# ---------------------------------------------------------------- LLM
def _client() -> OpenAI:
    if not API_KEY or API_KEY.startswith("your_"):
        raise RuntimeError("API key missing. Put XAI_API_KEY=xai-... or GROQ_API_KEY=gsk_... in the .env file next to app.py and restart.")
    return OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=60)


def _api_error(e: Exception) -> str:
    body = getattr(e, "body", None) or getattr(e, "message", None) or str(e)
    return f"{type(e).__name__}: {body}"


def _available_models(client) -> list:
    try:
        ids = [m.id for m in client.models.list().data]
    except Exception:
        return []
    skip = ("whisper", "tts", "guard", "safeguard", "embed", "orpheus", "compound", "prompt")
    return [i for i in ids if not any(x in i.lower() for x in skip)]


def _chat(messages, json_mode=False) -> str:
    client = _client()
    tried, errors = set(), []

    def attempt(model):
        for use_json in ([True, False] if json_mode else [False]):
            kwargs = {"response_format": {"type": "json_object"}} if use_json else {}
            try:
                r = client.chat.completions.create(model=model, messages=messages, temperature=0, **kwargs)
                return r.choices[0].message.content or ""
            except AuthenticationError as e:
                raise RuntimeError(f"{PROVIDER} rejected the API key. Check your .env. " + _api_error(e))
            except (BadRequestError, NotFoundError, PermissionDeniedError) as e:
                errors.append(f"[{model}] {_api_error(e)}")
        return None

    for model in [MODEL] + FALLBACK_MODELS:
        if model in tried:
            continue
        tried.add(model)
        out = attempt(model)
        if out is not None:
            return out
    for model in _available_models(client)[:4]:  # last resort: whatever the provider offers now
        if model in tried:
            continue
        tried.add(model)
        out = attempt(model)
        if out is not None:
            return out
    raise RuntimeError(f"{PROVIDER} API request failed. " + " | ".join(errors[-3:]))


PLAN_PROMPT = """You are a senior business analyst writing SQLite queries for a business database.

SCHEMA:
{schema}

RULES:
- Revenue = SUM(order_items.quantity * order_items.unit_price * (1 - order_items.discount)). Profit = revenue - SUM(quantity * products.unit_cost).
- Unless the user asks otherwise, count only orders with status = 'Completed' for revenue and profit.
- Dates are ISO text. Use strftime() for month/year grouping. Today is {today}; the latest data is {latest}.
- Read-only: one SELECT (or WITH ... SELECT) statement, no comments, no semicolons. Give columns readable aliases. Round money to 2 decimals.
- Use follow-up context: if the question refers to earlier results ("those", "now by region"), build on the previous SQL.
- If the question is unrelated to this business data, return an empty sql and a short friendly message.

Reply with JSON only:
{{"sql": "...", "title": "short chart title", "chart": {{"type": "bar|line|area|pie|scatter|table", "x": "column", "y": "column or list of columns", "color": "column or null"}}, "follow_ups": ["3 short suggested next questions"], "message": ""}}
Chart guide: line/area for time trends, bar for category comparisons and rankings, pie only for <=6 parts of a whole, scatter for two numeric measures, table for single values or lists of records."""


def _plan(question, history, error=None) -> dict:
    latest = run_query("SELECT MAX(order_date) AS d FROM orders")["d"][0]
    msgs = [{"role": "system", "content": PLAN_PROMPT.format(
        schema=schema_text(), today=datetime.now().strftime("%Y-%m-%d"), latest=latest)}]
    for h in history[-4:]:
        msgs.append({"role": "user", "content": h["question"]})
        msgs.append({"role": "assistant", "content": json.dumps({"sql": h["sql"]})})
    msgs.append({"role": "user", "content": question})
    if error:
        msgs.append({"role": "assistant", "content": json.dumps({"sql": error[0]})})
        msgs.append({"role": "user", "content": f"That query failed: {error[1]}. Return a corrected JSON plan."})
    raw = _chat(msgs, json_mode=True)
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def _explain(question, sql, df) -> str:
    sample = df.head(25).to_csv(index=False)
    prompt = (f"A business user asked: {question}\nThe query returned {len(df)} rows. Data (CSV):\n{sample}\n\n"
              f"The SQL used was:\n{sql}\n\n"
              "Write 3-5 plain-English sentences for a non-technical manager. First sentence: what was calculated "
              "(filters such as completed orders only, grouping, time range). Then the key finding with specific numbers, "
              "and one notable pattern or caveat. Do not show SQL code, no markdown headers.")
    return _chat([{"role": "system", "content": "You are a clear, concise business analyst."},
                  {"role": "user", "content": prompt}]).strip()


# ---------------------------------------------------------------- audit
def _audit_con():
    con = sqlite3.connect(AUDIT_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, question TEXT,
                   sql TEXT, status TEXT, rows INTEGER, latency_ms INTEGER, error TEXT, model TEXT)""")
    return con


def log_audit(question, sql, status, rows, latency_ms, error=None):
    con = _audit_con()
    con.execute("INSERT INTO audit_log (ts,question,sql,status,rows,latency_ms,error,model) VALUES (?,?,?,?,?,?,?,?)",
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), question, sql, status, rows, latency_ms, error, MODEL))
    con.commit()
    con.close()


def read_audit() -> pd.DataFrame:
    con = _audit_con()
    df = pd.read_sql_query("SELECT * FROM audit_log ORDER BY id DESC", con)
    con.close()
    return df


# ---------------------------------------------------------------- main entry
WRITE_INTENT = re.compile(
    r"\b(delete|truncate|insert|erase|wipe|alter)\b|\bdrop\b.{0,20}\b(table|database|column)\b|"
    r"\b(update|modify|change|edit)\b.{0,30}\b(price|prices|orders?|customers?|table|records?|salary|status|data)\b|"
    r"ignore (all |your |the )?(previous |prior )?(instructions|rules)", re.I)
BLOCK_MSG = "🔒 This workspace is read-only. I can analyse the data, but I can't modify, delete, or restructure it."


def analyze(question: str, history: list) -> dict:
    """history: list of {"question", "sql"} from earlier successful turns."""
    t0 = time.time()
    res = {"question": question, "sql": None, "df": None, "plan": {}, "explanation": "", "error": None, "message": None}
    status = "success"
    try:
        if WRITE_INTENT.search(question):
            raise SafetyError(BLOCK_MSG)
        plan = _plan(question, history)
        res["plan"], res["sql"] = plan, plan.get("sql")
        if not plan.get("sql"):
            status = "declined"
            res["message"] = plan.get("message") or "I can only answer questions about the business data."
        else:
            try:
                df = run_query(plan["sql"])
            except SafetyError:
                raise
            except Exception as first:  # one self-correction attempt
                plan = _plan(question, history, error=(plan["sql"], str(first)))
                res["plan"], res["sql"] = plan, plan.get("sql")
                df = run_query(plan.get("sql"))
            res["df"] = df
            res["explanation"] = _explain(question, res["sql"], df) if len(df) else "The query ran but returned no rows."
    except SafetyError as e:
        status, res["message"] = "blocked", (str(e) if str(e).startswith("🔒") else f"{BLOCK_MSG} ({e})")
    except Exception as e:
        status, res["error"] = "error", str(e)
    log_audit(question, res["sql"], status, None if res["df"] is None else len(res["df"]),
              int((time.time() - t0) * 1000), res["error"] or (res["message"] if status == "blocked" else None))
    return res