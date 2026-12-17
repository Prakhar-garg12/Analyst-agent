"""Creates a realistic sample business database (SQLite)."""
import os, random, sqlite3
from datetime import date, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "business.db")

SCHEMA = """
CREATE TABLE regions   (region_id INTEGER PRIMARY KEY, name TEXT, sales_target REAL);
CREATE TABLE employees (employee_id INTEGER PRIMARY KEY, name TEXT, role TEXT, region_id INTEGER REFERENCES regions, hire_date TEXT);
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, company TEXT, segment TEXT, industry TEXT, region_id INTEGER REFERENCES regions, signup_date TEXT);
CREATE TABLE products  (product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, list_price REAL, unit_cost REAL);
CREATE TABLE orders    (order_id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers, employee_id INTEGER REFERENCES employees, order_date TEXT, status TEXT);
CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders, product_id INTEGER REFERENCES products, quantity INTEGER, unit_price REAL, discount REAL);
"""

REGIONS = [("North America", 2_600_000), ("Europe", 2_000_000), ("India", 1_300_000),
           ("Asia Pacific", 1_500_000), ("Latin America", 800_000), ("Middle East & Africa", 700_000)]
PRODUCTS = [
    ("Insight Analytics Suite", "Software", 4800, 900), ("DataSync Connector", "Software", 1200, 200),
    ("Forecast Pro", "Software", 3600, 700), ("Secure Vault", "Software", 2400, 450),
    ("Workflow Automator", "Software", 2900, 520), ("Edge Gateway X1", "Hardware", 1800, 1100),
    ("Edge Gateway X2", "Hardware", 3200, 1900), ("Sensor Pack (10)", "Hardware", 950, 520),
    ("Rack Server R5", "Hardware", 7400, 5200), ("Smart Display 27", "Hardware", 640, 380),
    ("Implementation Package", "Services", 9500, 5600), ("Data Migration", "Services", 6200, 3500),
    ("Custom Integration", "Services", 8200, 4800), ("Security Audit", "Services", 4400, 2400),
    ("Premium Support (Annual)", "Support", 3000, 900), ("Standard Support (Annual)", "Support", 1400, 450),
    ("24x7 Priority Support", "Support", 5200, 1800), ("Admin Certification", "Training", 600, 150),
    ("Analyst Bootcamp", "Training", 1500, 380), ("Team Workshop (On-site)", "Training", 4200, 1500),
]
INDUSTRIES = ["Retail", "Healthcare", "Finance", "Manufacturing", "Logistics", "Education", "Telecom", "Energy"]
A = ["Northwind", "Bluepeak", "Ironbridge", "Greenfield", "Silverline", "Redwood", "Apex", "Harbor", "Crestview",
     "Lumen", "Vertex", "Orion", "Summit", "Cobalt", "Atlas", "Nimbus", "Pioneer", "Evergreen", "Zenith", "Falcon"]
B = ["Systems", "Group", "Labs", "Industries", "Partners", "Holdings", "Solutions", "Works", "Networks", "Co."]
FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Priya", "Chen", "Elena", "Omar", "Isabella", "Ravi", "Hannah",
         "Diego", "Aisha", "Lucas", "Mei", "Arjun", "Olivia", "Karan", "Zara", "Ethan", "Nina", "Vikram", "Julia"]
LAST = ["Sharma", "Patel", "Garcia", "Smith", "Kim", "Mueller", "Silva", "Khan", "Rossi", "Tan", "Nair", "Brown"]


def create_database(force: bool = False) -> None:
    if os.path.exists(DB_PATH):
        if not force:
            return
        os.remove(DB_PATH)
    rnd = random.Random(42)
    end = date(2026, 12, 15)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)

    con.executemany("INSERT INTO regions VALUES (?,?,?)", [(i + 1, n, t) for i, (n, t) in enumerate(REGIONS)])
    con.executemany("INSERT INTO products VALUES (?,?,?,?,?)", [(i + 1, *p) for i, p in enumerate(PRODUCTS)])

    emps = []
    for i in range(24):
        role = "Sales Manager" if i < 6 else rnd.choice(["Sales Rep", "Sales Rep", "Account Executive"])
        hired = date(2021, 1, 1) + timedelta(days=rnd.randint(0, 1500))
        emps.append((i + 1, f"{FIRST[i]} {rnd.choice(LAST)}", role, i % 6 + 1, hired.isoformat()))
    con.executemany("INSERT INTO employees VALUES (?,?,?,?,?)", emps)
    reps_by_region = {r: [e[0] for e in emps if e[3] == r] for r in range(1, 7)}

    customers = []
    for i in range(400):
        seg = rnd.choices(["Enterprise", "Mid-Market", "SMB"], [15, 35, 50])[0]
        reg = rnd.choices(range(1, 7), [28, 24, 16, 14, 9, 9])[0]
        signup = date(2023, 6, 1) + timedelta(days=rnd.randint(0, 1200))
        customers.append((i + 1, f"{rnd.choice(A)} {rnd.choice(B)} {i + 1}", seg, rnd.choice(INDUSTRIES), reg, signup.isoformat()))
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", customers)

    prices = {i + 1: p[2] for i, p in enumerate(PRODUCTS)}
    weights = [6, 5, 4, 4, 4, 3, 2, 4, 1, 3, 2, 2, 2, 2, 4, 5, 2, 3, 2, 1]
    qty_mult = {"Enterprise": 4, "Mid-Market": 2, "SMB": 1}
    item_id = 1
    for oid in range(1, 4201):
        c = rnd.choice(customers)
        s = date.fromisoformat(c[6 - 1])
        d = s + timedelta(days=int((end - s).days * rnd.random() ** 0.85))
        if d.month in (11, 12) and rnd.random() < 0.3:  # seasonal Q4 bump
            d = min(d, end)
        status = rnd.choices(["Completed", "Cancelled", "Refunded"], [92, 5, 3])[0]
        if (end - d).days < 10:
            status = "Pending"
        con.execute("INSERT INTO orders VALUES (?,?,?,?,?)",
                    (oid, c[0], rnd.choice(reps_by_region[c[4]]), d.isoformat(), status))
        for pid in set(rnd.choices(range(1, 21), weights, k=rnd.randint(1, 4))):
            q = rnd.randint(1, 3) * qty_mult[c[2]]
            price = round(prices[pid] * (1 + (d.year - 2024) * 0.03), 2)  # gentle price inflation
            con.execute("INSERT INTO order_items VALUES (?,?,?,?,?,?)",
                        (item_id, oid, pid, q, price, rnd.choice([0, 0, 0, 0.05, 0.1, 0.15])))
            item_id += 1
    con.commit()
    con.close()


if __name__ == "__main__":
    create_database(force=True)
    print("Created", DB_PATH)
