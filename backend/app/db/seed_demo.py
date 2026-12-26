from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from app.security.crypto import hash_password

DEMO_ACCOUNTS: tuple[dict[str, str], ...] = (
    {
        "id": "usr_acme_admin",
        "email": "admin@acme.local",
        "name": "Maya Patel",
        "role": "admin",
        "tenant_id": "acme_global",
        "tenant_name": "Acme Global",
        "password_env_default": "AdminDemo!2026",
    },
    {
        "id": "usr_acme_analyst",
        "email": "analyst@acme.local",
        "name": "Liam Chen",
        "role": "analyst",
        "tenant_id": "acme_global",
        "tenant_name": "Acme Global",
        "password_env_default": "AnalystDemo!2026",
    },
    {
        "id": "usr_acme_viewer",
        "email": "viewer@acme.local",
        "name": "Sofia Garcia",
        "role": "viewer",
        "tenant_id": "acme_global",
        "tenant_name": "Acme Global",
        "password_env_default": "ViewerDemo!2026",
    },
    {
        "id": "usr_nordic_admin",
        "email": "admin@nordic.local",
        "name": "Freja Lindqvist",
        "role": "admin",
        "tenant_id": "nordic_retail",
        "tenant_name": "Nordic Retail",
        "password_env_default": "AdminDemo!2026",
    },
    {
        "id": "usr_nordic_analyst",
        "email": "analyst@nordic.local",
        "name": "Mikkel Sorensen",
        "role": "analyst",
        "tenant_id": "nordic_retail",
        "tenant_name": "Nordic Retail",
        "password_env_default": "AnalystDemo!2026",
    },
    {
        "id": "usr_nordic_viewer",
        "email": "viewer@nordic.local",
        "name": "Aino Korhonen",
        "role": "viewer",
        "tenant_id": "nordic_retail",
        "tenant_name": "Nordic Retail",
        "password_env_default": "ViewerDemo!2026",
    },
)

DEMO_CONNECTION_ID = "conn_demo_sqlite"

_ANALYTICS_DDL = """
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    budget REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    full_name TEXT NOT NULL,
    title TEXT NOT NULL,
    region TEXT NOT NULL,
    salary REAL NOT NULL,
    hire_date TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    company_name TEXT NOT NULL,
    contact_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    segment TEXT NOT NULL,
    region TEXT NOT NULL,
    country TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price REAL NOT NULL,
    unit_cost REAL NOT NULL,
    is_active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    product_id INTEGER NOT NULL REFERENCES products(id),
    warehouse_region TEXT NOT NULL,
    quantity_on_hand INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL,
    last_restocked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL,
    region TEXT NOT NULL,
    currency TEXT NOT NULL,
    discount_pct REAL NOT NULL,
    total_amount REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    discount_amount REAL NOT NULL,
    line_total REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    sale_date TEXT NOT NULL,
    region TEXT NOT NULL,
    channel TEXT NOT NULL,
    revenue REAL NOT NULL,
    cost REAL NOT NULL,
    profit REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    payment_date TEXT NOT NULL,
    amount REAL NOT NULL,
    method TEXT NOT NULL,
    status TEXT NOT NULL,
    card_last4 TEXT
);

CREATE INDEX IF NOT EXISTS idx_departments_tenant ON departments(tenant_id);
CREATE INDEX IF NOT EXISTS idx_employees_tenant_dept ON employees(tenant_id, department_id);
CREATE INDEX IF NOT EXISTS idx_customers_tenant_region ON customers(tenant_id, region);
CREATE INDEX IF NOT EXISTS idx_products_tenant_cat ON products(tenant_id, category);
CREATE INDEX IF NOT EXISTS idx_inventory_tenant_prod ON inventory(tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_orders_tenant_date ON orders(tenant_id, order_date);
CREATE INDEX IF NOT EXISTS idx_orders_tenant_cust ON orders(tenant_id, customer_id);
CREATE INDEX IF NOT EXISTS idx_order_items_tenant_ord ON order_items(tenant_id, order_id);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_date ON sales(tenant_id, sale_date);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_prod ON sales(tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_payments_tenant_ord ON payments(tenant_id, order_id);
"""

_STATE_DDL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    tenant_name TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS db_connections (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    name TEXT NOT NULL,
    engine TEXT NOT NULL,
    host_display TEXT NOT NULL,
    database_name TEXT NOT NULL,
    encrypted_dsn TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    is_read_only INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'connected',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS query_history (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    user_role TEXT NOT NULL,
    connection_id TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    is_live_llm INTEGER NOT NULL,
    generated_sql TEXT,
    rewritten_sql TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    execution_ms REAL NOT NULL DEFAULT 0,
    total_ms REAL NOT NULL DEFAULT 0,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd REAL NOT NULL DEFAULT 0,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    cost_level TEXT,
    cost_score INTEGER,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_queries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    question TEXT NOT NULL,
    sql_text TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS security_audit_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT,
    user_email TEXT,
    user_role TEXT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    action TEXT NOT NULL,
    outcome TEXT NOT NULL,
    reason TEXT NOT NULL,
    signals_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_metrics (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    estimated_cost_usd REAL NOT NULL,
    latency_ms REAL NOT NULL,
    cache_hit INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_history_tenant_user ON query_history(tenant_id, user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_saved_tenant_user ON saved_queries(tenant_id, user_id);
CREATE INDEX IF NOT EXISTS idx_audit_tenant_time ON security_audit_events(tenant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_metrics_tenant_time ON usage_metrics(tenant_id, created_at);
"""

_REGIONS = ("North America", "Europe", "APAC", "LATAM")
_COUNTRIES = {
    "North America": ("United States", "Canada"),
    "Europe": ("Germany", "United Kingdom", "Sweden", "Norway", "France"),
    "APAC": ("Singapore", "Japan", "Australia", "India"),
    "LATAM": ("Brazil", "Mexico", "Colombia"),
}
_SEGMENTS = ("Enterprise", "Mid-Market", "SMB")
_CHANNELS = ("Direct", "Partner", "Online")
_ORDER_STATUSES = ("completed", "completed", "completed", "shipped", "processing", "cancelled", "refunded")
_PAYMENT_METHODS = ("card", "wire", "ach", "invoice")

_FIRST_NAMES = (
    "Elena", "Marcus", "Priya", "Jonas", "Hannah", "Devon", "Sora", "Lucas",
    "Nadia", "Owen", "Mei", "Carlos", "Ingrid", "Tariq", "Chloe", "Victor",
    "Amara", "Felix", "Zara", "Noah", "Keiko", "Mateo", "Astrid", "Raj",
)
_LAST_NAMES = (
    "Vance", "Lindholm", "Kulkarni", "Mercer", "Okafor", "Takahashi", "Santos",
    "Bauer", "Haddad", "Bergstrom", "Park", "Rossi", "Diaz", "Nguyen", "Clark", "Sato",
)

_TENANT_CATALOGS = {
    "acme_global": {
        "departments": [
            ("Cloud Platform", "North America", 4_200_000.0),
            ("Enterprise Sales", "North America", 3_100_000.0),
            ("Security Engineering", "Europe", 2_850_000.0),
            ("Analytics & AI", "APAC", 2_400_000.0),
            ("Customer Success", "Europe", 1_900_000.0),
            ("Hardware Systems", "LATAM", 1_650_000.0),
        ],
        "products": [
            ("AC-CLD-01", "Sentinel Cloud Core", "Cloud Software", 1850.0, 520.0),
            ("AC-CLD-02", "EdgeMesh Gateway", "Cloud Software", 1290.0, 390.0),
            ("AC-SEC-01", "ZeroTrust Vault", "Security", 2400.0, 680.0),
            ("AC-SEC-02", "ThreatScope SIEM", "Security", 3100.0, 910.0),
            ("AC-ANL-01", "PulseBI Suite", "Analytics", 1590.0, 410.0),
            ("AC-ANL-02", "VectorFlow Engine", "Analytics", 2750.0, 820.0),
            ("AC-HRD-01", "Helios Rack Node", "Hardware", 4200.0, 2650.0),
            ("AC-HRD-02", "Orion HSM Appliance", "Hardware", 5600.0, 3400.0),
            ("AC-SVC-01", "Enterprise Onboarding", "Services", 1400.0, 640.0),
            ("AC-SVC-02", "24x7 Security Advisory", "Services", 2900.0, 1280.0),
            ("AC-CLD-03", "DataStream Relay", "Cloud Software", 980.0, 290.0),
            ("AC-SEC-03", "KeyGuard KMS", "Security", 1120.0, 340.0),
        ],
        "companies": [
            "Vertex Financial", "Meridian Health", "Atlas Logistics", "Cobalt Energy",
            "Stratos Telecom", "Harbor Capital", "Keystone Retail", "Summit BioLabs",
            "Pinnacle Freight", "Vanguard Media", "Clearview Insurance", "BluePeak Tech",
            "Ironwood Mfg", "Cascadia Grid", "Sterling Pharma", "Redwood Cloud",
            "Nova Aero", "Horizon Rail", "Crestline Foods", "Solstice Solar",
            "Apex Marine", "Granite Mining", "Beacon EdTech", "Bridgewater Corp",
            "Aurora Telecom", "Evergreen Agro", "Silverline Auto", "Pacific Ports",
            "Quantum Circuits", "Civic Transit", "Kestrel Security", "Vector Robotics",
            "Northstar Bank", "Ember Gaming", "Tidal Waterworks", "Onyx Hospitality",
            "Halcyon Energy", "Cypress Legal", "Veridian Foods", "Alder Systems",
        ],
    },
    "nordic_retail": {
        "departments": [
            ("Nordic E-Commerce", "Europe", 3_600_000.0),
            ("Supply Chain", "Europe", 2_750_000.0),
            ("Retail Analytics", "Europe", 1_950_000.0),
            ("Store Operations", "North America", 2_200_000.0),
            ("Merchandising", "APAC", 1_800_000.0),
            ("Payments & Risk", "Europe", 1_500_000.0),
        ],
        "products": [
            ("NR-CLD-01", "Fjord POS Cloud", "Cloud Software", 920.0, 280.0),
            ("NR-CLD-02", "Krono Inventory Hub", "Cloud Software", 1180.0, 340.0),
            ("NR-HRD-01", "Polar Kiosk Terminal", "Hardware", 2450.0, 1520.0),
            ("NR-HRD-02", "Lumen Smart Shelf", "Hardware", 1640.0, 990.0),
            ("NR-ANL-01", "BasketIQ Forecast", "Analytics", 1420.0, 390.0),
            ("NR-ANL-02", "Footfall Vision Pro", "Analytics", 1980.0, 610.0),
            ("NR-SEC-01", "NordPay Fraud Shield", "Security", 1750.0, 520.0),
            ("NR-SEC-02", "PCI Vault Edge", "Security", 2150.0, 690.0),
            ("NR-SVC-01", "Store Rollout Pack", "Services", 1320.0, 610.0),
            ("NR-SVC-02", "Seasonal Ops Support", "Services", 1850.0, 880.0),
            ("NR-CLD-03", "Omnichannel Sync", "Cloud Software", 760.0, 210.0),
            ("NR-HRD-03", "RFID Gate Scanner", "Hardware", 1890.0, 1170.0),
        ],
        "companies": [
            "Baltic Mart", "Oslo Outdoors", "Stockholm Home", "Copenhagen Style",
            "Helsinki Living", "Bergen Fresh", "Malmo Apparel", "Gothenburg Gear",
            "Tampere Audio", "Aarhus Kitchen", "Reykjavik Wool", "Uppsala Books",
            "Trondheim Bikes", "Odense Craft", "Turku Design", "Stavanger Marine",
            "Espoo Electronics", "Lund Garden", "Vasteras Decor", "Aalborg Market",
            "Haparanda Goods", "Tromso Expedition", "Rovaniemi Travel", "Karlstad Timber",
            "Nordic Pharmacy", "Skane Organics", "Jutland Foods", "Scandia Sports",
            "Birka Toys", "Fjell Coffee", "Kattegat Shoes", "Sarek Apparel",
            "Vasa Furniture", "Kiruna Tools", "Koge Bakery", "Boras Textiles",
            "Umea Wellness", "Visby Ceramics", "Pitea Music", "Narvik Supply",
        ],
    },
}


def seed_analytics_db(db_path: Path, *, force: bool = False) -> None:
    """Create and deterministically seed the 9-table analytics SQLite database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(_ANALYTICS_DDL)

        existing = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if existing >= 2400 and not force:
            return
        if force:
            for tbl in (
                "payments",
                "sales",
                "order_items",
                "orders",
                "inventory",
                "products",
                "customers",
                "employees",
                "departments",
            ):
                conn.execute(f"DELETE FROM {tbl}")

        rng = random.Random(42)
        today = date.today()
        start_date = today - timedelta(days=545)  # ~18 months ending today

        dept_id = 1
        emp_id = 1
        cust_id = 1
        prod_id = 1
        inv_id = 1
        ord_id = 1
        oi_id = 1
        sale_id = 1
        pay_id = 1

        dept_rows: list[tuple] = []
        emp_rows: list[tuple] = []
        cust_rows: list[tuple] = []
        prod_rows: list[tuple] = []
        inv_rows: list[tuple] = []
        ord_rows: list[tuple] = []
        oi_rows: list[tuple] = []
        sale_rows: list[tuple] = []
        pay_rows: list[tuple] = []

        for tenant_id, catalog in _TENANT_CATALOGS.items():
            tenant_dept_ids: list[int] = []
            for d_name, d_region, d_budget in catalog["departments"]:
                dept_rows.append((dept_id, tenant_id, d_name, d_region, d_budget))
                tenant_dept_ids.append(dept_id)
                dept_id += 1

            tenant_emp_ids: list[int] = []
            titles = (
                "Account Executive", "Senior Engineer", "Solutions Architect",
                "Data Analyst", "Security Lead", "Sales Director", "Customer Manager",
            )
            for i in range(28):
                fn = rng.choice(_FIRST_NAMES)
                ln = rng.choice(_LAST_NAMES)
                d_fk = tenant_dept_ids[i % len(tenant_dept_ids)]
                title = titles[i % len(titles)]
                base_salary = 148000 if "Director" in title else 128000 if "Lead" in title or "Architect" in title else 96000
                salary = round(base_salary + rng.randint(-12000, 38000) + (d_fk % 3) * 6500, 2)
                hire = (today - timedelta(days=rng.randint(120, 1800))).isoformat()
                emp_rows.append(
                    (
                        emp_id,
                        tenant_id,
                        d_fk,
                        f"{fn} {ln}",
                        title,
                        rng.choice(_REGIONS),
                        salary,
                        hire,
                        "active" if rng.random() > 0.08 else "inactive",
                    )
                )
                tenant_emp_ids.append(emp_id)
                emp_id += 1

            tenant_cust_ids: list[int] = []
            for idx, company in enumerate(catalog["companies"]):
                reg = _REGIONS[idx % len(_REGIONS)]
                country = rng.choice(_COUNTRIES[reg])
                c_fn = rng.choice(_FIRST_NAMES)
                c_ln = rng.choice(_LAST_NAMES)
                slug = company.lower().replace(" ", "")
                email = f"{c_fn.lower()}.{c_ln.lower()}@{slug}.example"
                phone = f"+1-555-{rng.randint(200, 899)}-{rng.randint(1000, 9999)}"
                created = (start_date - timedelta(days=rng.randint(10, 400))).isoformat()
                cust_rows.append(
                    (
                        cust_id,
                        tenant_id,
                        company,
                        f"{c_fn} {c_ln}",
                        email,
                        phone,
                        rng.choice(_SEGMENTS),
                        reg,
                        country,
                        created,
                    )
                )
                tenant_cust_ids.append(cust_id)
                cust_id += 1

            tenant_prod_map: list[tuple[int, float, float, int]] = []
            for p_idx, (sku, p_name, p_cat, u_price, u_cost) in enumerate(catalog["products"]):
                prod_rows.append((prod_id, tenant_id, sku, p_name, p_cat, u_price, u_cost, 1))
                linked_dept = tenant_dept_ids[p_idx % len(tenant_dept_ids)]
                tenant_prod_map.append((prod_id, u_price, u_cost, linked_dept))
                # Inventory rows across 2 warehouse regions per product; deliberately create low-stock items!
                for w_idx in range(2):
                    w_reg = _REGIONS[(p_idx + w_idx) % len(_REGIONS)]
                    reorder = rng.randint(25, 60)
                    if p_idx in (0, 2, 6) and w_idx == 0:
                        qty = rng.randint(4, max(5, reorder - 8))  # guaranteed low inventory
                    else:
                        qty = rng.randint(reorder + 15, reorder + 240)
                    restocked = (today - timedelta(days=rng.randint(2, 75))).isoformat()
                    inv_rows.append((inv_id, tenant_id, prod_id, w_reg, qty, reorder, restocked))
                    inv_id += 1
                prod_id += 1

            # 1,260 orders per tenant spread across 18 months ending today (heavier recent growth!)
            total_orders = 1260
            for o_idx in range(total_orders):
                # Skew slightly towards recent months for realistic growth curve
                days_span = (today - start_date).days
                if o_idx % 5 == 0:
                    day_offset = rng.randint(max(0, days_span - 60), days_span)
                else:
                    day_offset = rng.randint(0, days_span)
                o_date = (start_date + timedelta(days=day_offset)).isoformat()
                cust_fk = rng.choice(tenant_cust_ids)
                emp_fk = rng.choice(tenant_emp_ids)
                reg = rng.choice(_REGIONS)
                status = rng.choice(_ORDER_STATUSES)
                disc_pct = rng.choice((0.0, 0.0, 5.0, 10.0, 12.5, 15.0))
                currency = "USD" if reg != "Europe" else "EUR"

                n_items = rng.randint(2, 3)
                chosen_prods = rng.sample(tenant_prod_map, k=n_items)
                order_total = 0.0
                pending_items: list[tuple] = []
                pending_sales: list[tuple] = []
                for p_fk, u_price, u_cost, d_fk in chosen_prods:
                    qty = rng.randint(1, 6)
                    gross = round(qty * u_price, 2)
                    disc_amt = round(gross * (disc_pct / 100.0), 2)
                    net = round(gross - disc_amt, 2)
                    cogs = round(qty * u_cost, 2)
                    profit = round(net - cogs, 2)
                    order_total += net
                    pending_items.append((oi_id, tenant_id, ord_id, p_fk, qty, u_price, disc_amt, net))
                    oi_id += 1
                    if status not in ("cancelled",):
                        pending_sales.append(
                            (
                                sale_id,
                                tenant_id,
                                ord_id,
                                p_fk,
                                d_fk,
                                o_date,
                                reg,
                                rng.choice(_CHANNELS),
                                net,
                                cogs,
                                profit,
                            )
                        )
                        sale_id += 1

                order_total = round(order_total, 2)
                ord_rows.append((ord_id, tenant_id, cust_fk, emp_fk, o_date, status, reg, currency, disc_pct, order_total))
                oi_rows.extend(pending_items)
                sale_rows.extend(pending_sales)

                method = rng.choice(_PAYMENT_METHODS)
                if status in ("completed", "shipped"):
                    p_status = "paid"
                elif status == "processing":
                    p_status = rng.choice(("paid", "pending", "pending"))
                elif status == "refunded":
                    p_status = "refunded"
                else:
                    p_status = "failed"
                card_last4 = f"{rng.randint(1000, 9999)}" if method == "card" else None
                pay_date = (date.fromisoformat(o_date) + timedelta(days=rng.randint(0, 5))).isoformat()
                if pay_date > today.isoformat():
                    pay_date = today.isoformat()
                pay_rows.append((pay_id, tenant_id, ord_id, pay_date, order_total, method, p_status, card_last4))
                pay_id += 1
                ord_id += 1

        conn.executemany("INSERT INTO departments VALUES (?,?,?,?,?)", dept_rows)
        conn.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?,?,?)", emp_rows)
        conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?,?)", cust_rows)
        conn.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?)", prod_rows)
        conn.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?,?)", inv_rows)
        conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?)", ord_rows)
        conn.executemany("INSERT INTO order_items VALUES (?,?,?,?,?,?,?,?)", oi_rows)
        conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?,?,?,?,?)", sale_rows)
        conn.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)", pay_rows)
        conn.commit()
    finally:
        conn.close()


def seed_state_db(
    state_db_path: Path,
    demo_db_path: Path,
    *,
    enable_demo_auth: bool = True,
    app_env: str = "development",
) -> None:
    """Create App State SQLite tables and idempotently seed synthetic demo users & demo DB entry."""
    from datetime import UTC, datetime

    allow_demo_seed = enable_demo_auth and app_env not in {"production", "staging"}

    state_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(state_db_path))
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(_STATE_DDL)
        now_iso = datetime.now(tz=UTC).isoformat()

        if allow_demo_seed:
            for acct in DEMO_ACCOUNTS:
                exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (acct["email"],)).fetchone()
                if not exists:
                    pw_hash = hash_password(acct["password_env_default"])
                    conn.execute(
                        """INSERT INTO users
                        (id, email, name, password_hash, role, tenant_id, tenant_name, is_demo, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                        (
                            acct["id"],
                            acct["email"],
                            acct["name"],
                            pw_hash,
                            acct["role"],
                            acct["tenant_id"],
                            acct["tenant_name"],
                            now_iso,
                        ),
                    )

            # Register the shared demo read-only SQLite connection per tenant view (idempotent)
            for tenant_id in ("acme_global", "nordic_retail"):
                conn_id = f"{DEMO_CONNECTION_ID}_{tenant_id}"
                exists = conn.execute("SELECT 1 FROM db_connections WHERE id = ?", (conn_id,)).fetchone()
                if not exists:
                    conn.execute(
                        """INSERT INTO db_connections
                        (id, tenant_id, name, engine, host_display, database_name, encrypted_dsn,
                         is_demo, is_read_only, status, created_by, created_at)
                        VALUES (?, ?, ?, 'sqlite', 'local-sandbox (mode=ro)', ?, NULL, 1, 1, 'connected', 'system', ?)""",
                        (
                            conn_id,
                            tenant_id,
                            "Enterprise Analytics Demo DB",
                            demo_db_path.name,
                            now_iso,
                        ),
                    )
        conn.commit()
    finally:
        conn.close()


def ensure_databases_seeded(
    state_db_path: Path,
    demo_db_path: Path,
    *,
    enable_demo_auth: bool = True,
    app_env: str = "development",
) -> None:
    if enable_demo_auth and app_env not in {"production", "staging"}:
        seed_analytics_db(demo_db_path)
    seed_state_db(
        state_db_path,
        demo_db_path,
        enable_demo_auth=enable_demo_auth,
        app_env=app_env,
    )
