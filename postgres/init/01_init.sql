-- =============================================================================
-- SentinelSQL — PostgreSQL 17 Initialization Script (Schema + Least-Privilege + RLS)
-- =============================================================================
-- Aligned 1:1 with backend/app/db/schema_meta.py (DEMO_TABLES).
--
-- SECURITY NOTICE:
--   1. The role password 'CHANGE_ME_IN_PRODUCTION' below is an explicit placeholder.
--      Rotate it immediately via secrets manager / ALTER ROLE before exposing
--      PostgreSQL outside an isolated local dev container:
--        ALTER ROLE sentinelsql_readonly WITH PASSWORD '<strong-random-password>';
--   2. Every table enforces PostgreSQL Row-Level Security (RLS) keyed on
--      current_setting('app.tenant_id', true). When app.tenant_id is unset or
--      empty, queries from sentinelsql_readonly fail closed and return 0 rows.
--   3. Because ALTER ROLE ... SET GUCs (statement_timeout, default_transaction_read_only)
--      are session-adjustable by a direct DB client, never expose raw DB credentials
--      to untrusted users. For strict multi-tier direct DB isolation, use separate
--      column-scoped DB roles (omitting employees.salary, customers.email,
--      customers.phone, payments.card_last4) behind a transaction pooler.
--   4. RBAC-restricted columns (enforced deterministically by SQLGlot AST guardrails):
--        employees.salary, customers.email, customers.phone, payments.card_last4
--
-- SYNTHETIC STARTER SAMPLE NOTICE:
--   The INSERT block at the bottom seeds a minimal, synthetic starter dataset for
--   tenants 'acme_global' and 'nordic_retail' so RLS checks work out-of-the-box.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. Core 9 Enterprise Tables (aligned 1:1 with DEMO_SCHEMA_MAP)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS departments (
    id              BIGSERIAL PRIMARY KEY,
    tenant_id       TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    name            TEXT NOT NULL,
    region          TEXT NOT NULL,
    budget          NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (budget >= 0),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, name)
);

CREATE TABLE IF NOT EXISTS employees (
    id              BIGSERIAL PRIMARY KEY,
    tenant_id       TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    department_id   BIGINT NOT NULL,
    full_name       TEXT NOT NULL,
    title           TEXT NOT NULL,
    region          TEXT NOT NULL,
    salary          NUMERIC(12, 2) NOT NULL CHECK (salary >= 0),
    hire_date       DATE NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('active', 'inactive')),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, department_id) REFERENCES departments (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS customers (
    id              BIGSERIAL PRIMARY KEY,
    tenant_id       TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    company_name    TEXT NOT NULL,
    contact_name    TEXT NOT NULL,
    email           TEXT NOT NULL,
    phone           TEXT NOT NULL,
    segment         TEXT NOT NULL CHECK (segment IN ('Enterprise', 'Mid-Market', 'SMB')),
    region          TEXT NOT NULL,
    country         TEXT NOT NULL,
    created_at      DATE NOT NULL,
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS products (
    id              BIGSERIAL PRIMARY KEY,
    tenant_id       TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    sku             TEXT NOT NULL,
    name            TEXT NOT NULL,
    category        TEXT NOT NULL,
    unit_price      NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0),
    unit_cost       NUMERIC(12, 2) NOT NULL CHECK (unit_cost >= 0),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, sku)
);

CREATE TABLE IF NOT EXISTS inventory (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    product_id          BIGINT NOT NULL,
    warehouse_region    TEXT NOT NULL,
    quantity_on_hand    INTEGER NOT NULL DEFAULT 0 CHECK (quantity_on_hand >= 0),
    reorder_level       INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
    last_restocked_at   DATE NOT NULL,
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, product_id, warehouse_region),
    FOREIGN KEY (tenant_id, product_id) REFERENCES products (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS orders (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    customer_id         BIGINT NOT NULL,
    employee_id         BIGINT NOT NULL,
    order_date          DATE NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('completed', 'processing', 'shipped', 'cancelled', 'refunded')),
    region              TEXT NOT NULL,
    currency            CHAR(3) NOT NULL DEFAULT 'USD',
    discount_pct        NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (discount_pct >= 0 AND discount_pct <= 100),
    total_amount        NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers (tenant_id, id),
    FOREIGN KEY (tenant_id, employee_id) REFERENCES employees (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS order_items (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    order_id            BIGINT NOT NULL,
    product_id          BIGINT NOT NULL,
    quantity            INTEGER NOT NULL CHECK (quantity > 0),
    unit_price          NUMERIC(12, 2) NOT NULL CHECK (unit_price >= 0),
    discount_amount     NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    line_total          NUMERIC(14, 2) NOT NULL CHECK (line_total >= 0),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders (tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, product_id) REFERENCES products (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS sales (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    order_id            BIGINT NOT NULL,
    product_id          BIGINT NOT NULL,
    department_id       BIGINT NOT NULL,
    sale_date           DATE NOT NULL,
    region              TEXT NOT NULL,
    channel             TEXT NOT NULL CHECK (channel IN ('Direct', 'Partner', 'Online')),
    revenue             NUMERIC(14, 2) NOT NULL CHECK (revenue >= 0),
    cost                NUMERIC(14, 2) NOT NULL CHECK (cost >= 0),
    profit              NUMERIC(14, 2) NOT NULL,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders (tenant_id, id),
    FOREIGN KEY (tenant_id, product_id) REFERENCES products (tenant_id, id),
    FOREIGN KEY (tenant_id, department_id) REFERENCES departments (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS payments (
    id                  BIGSERIAL PRIMARY KEY,
    tenant_id           TEXT NOT NULL CHECK (btrim(tenant_id) <> '' AND length(tenant_id) <= 64),
    order_id            BIGINT NOT NULL,
    payment_date        DATE NOT NULL,
    amount              NUMERIC(14, 2) NOT NULL CHECK (amount >= 0),
    method              TEXT NOT NULL CHECK (method IN ('card', 'wire', 'ach', 'invoice')),
    status              TEXT NOT NULL CHECK (status IN ('paid', 'pending', 'failed', 'refunded')),
    card_last4          CHAR(4),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders (tenant_id, id)
);

-- -----------------------------------------------------------------------------
-- 2. Indexes (tenant-leading indexes align with RLS predicates & analytics joins)
-- -----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_departments_tenant ON departments (tenant_id);
CREATE INDEX IF NOT EXISTS idx_employees_tenant_dept ON employees (tenant_id, department_id);
CREATE INDEX IF NOT EXISTS idx_customers_tenant_segment ON customers (tenant_id, segment);
CREATE INDEX IF NOT EXISTS idx_customers_tenant_region ON customers (tenant_id, region);
CREATE INDEX IF NOT EXISTS idx_products_tenant_category ON products (tenant_id, category);
CREATE INDEX IF NOT EXISTS idx_inventory_tenant_product ON inventory (tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_orders_tenant_date ON orders (tenant_id, order_date DESC);
CREATE INDEX IF NOT EXISTS idx_orders_tenant_customer ON orders (tenant_id, customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_tenant_status ON orders (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_order_items_tenant_order ON order_items (tenant_id, order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_tenant_product ON order_items (tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_date ON sales (tenant_id, sale_date DESC);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_dept_date ON sales (tenant_id, department_id, sale_date DESC);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_product ON sales (tenant_id, product_id);
CREATE INDEX IF NOT EXISTS idx_sales_tenant_region ON sales (tenant_id, region);
CREATE INDEX IF NOT EXISTS idx_payments_tenant_order ON payments (tenant_id, order_id);
CREATE INDEX IF NOT EXISTS idx_payments_tenant_date ON payments (tenant_id, payment_date DESC);
CREATE INDEX IF NOT EXISTS idx_payments_tenant_status ON payments (tenant_id, status);

-- -----------------------------------------------------------------------------
-- 3. Dedicated Least-Privilege Read-Only Role (sentinelsql_readonly)
-- -----------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sentinelsql_readonly') THEN
        CREATE ROLE sentinelsql_readonly
            LOGIN
            -- PLACEHOLDER ONLY — MUST BE ROTATED BEFORE ANY PRODUCTION USE
            PASSWORD 'CHANGE_ME_IN_PRODUCTION'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION
            NOBYPASSRLS
            CONNECTION LIMIT 20;
    END IF;
END
$$;

-- Enforce read-only defaults and runtime timeouts at the role level.
ALTER ROLE sentinelsql_readonly SET default_transaction_read_only = on;
ALTER ROLE sentinelsql_readonly SET statement_timeout = '5s';
ALTER ROLE sentinelsql_readonly SET idle_in_transaction_session_timeout = '10s';
ALTER ROLE sentinelsql_readonly SET lock_timeout = '2s';
ALTER ROLE sentinelsql_readonly SET search_path = public;

-- Lock down default PUBLIC access (including TEMP table creation) on DB and schema.
DO $$
BEGIN
    EXECUTE format('REVOKE CREATE, TEMP ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO sentinelsql_readonly', current_database());
END
$$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO sentinelsql_readonly;

-- Strip existing privileges and prevent accidental future default grants.
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM sentinelsql_readonly;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM sentinelsql_readonly;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM sentinelsql_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, sentinelsql_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, sentinelsql_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM PUBLIC, sentinelsql_readonly;

GRANT SELECT ON TABLE
    departments,
    employees,
    customers,
    products,
    inventory,
    orders,
    order_items,
    sales,
    payments
TO sentinelsql_readonly;

-- -----------------------------------------------------------------------------
-- 4. Row-Level Security (RLS) on All 9 Tables — Fail-Closed Tenant Isolation
-- -----------------------------------------------------------------------------

DO $$
DECLARE
    tbl TEXT;
    tables TEXT[] := ARRAY[
        'departments',
        'employees',
        'customers',
        'products',
        'inventory',
        'orders',
        'order_items',
        'sales',
        'payments'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', tbl);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation_select ON %I', tbl);
        EXECUTE format(
            $policy$
            CREATE POLICY tenant_isolation_select ON %I
                FOR SELECT
                TO sentinelsql_readonly
                USING (
                    NULLIF(current_setting('app.tenant_id', true), '') IS NOT NULL
                    AND tenant_id = current_setting('app.tenant_id', true)
                )
            $policy$,
            tbl
        );
    END LOOP;
END
$$;

-- -----------------------------------------------------------------------------
-- 5. Synthetic Starter Sample Data (NON-PII / synthetic placeholders, idempotent)
-- -----------------------------------------------------------------------------

INSERT INTO departments (id, tenant_id, name, region, budget) VALUES
    (1, 'acme_global',   'Engineering',  'North America', 2500000.00),
    (2, 'acme_global',   'Sales',        'North America', 1800000.00),
    (3, 'nordic_retail', 'Retail Ops',   'Europe',        1200000.00),
    (4, 'nordic_retail', 'Supply Chain', 'Europe',         950000.00)
ON CONFLICT DO NOTHING;

INSERT INTO employees (id, tenant_id, department_id, full_name, title, region, salary, hire_date, status) VALUES
    (1, 'acme_global',   2, 'Alex Mercer', 'VP Sales',        'North America', 195000.00, '2022-03-14', 'active'),
    (2, 'nordic_retail', 3, 'Astrid Lind', 'Retail Director', 'Europe',        165000.00, '2021-09-01', 'active')
ON CONFLICT DO NOTHING;

INSERT INTO customers (id, tenant_id, company_name, contact_name, email, phone, segment, region, country, created_at) VALUES
    (1, 'acme_global',   'Northwind Demo Corp', 'Jordan Lee',   'billing@northwind.example', '+1-555-0101',  'Enterprise', 'North America', 'United States', '2024-02-10'),
    (2, 'nordic_retail', 'Fjord Market AB',     'Maja Lindholm','orders@fjord.example',      '+46-555-0102', 'Mid-Market', 'Europe',        'Sweden',        '2024-04-18')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, tenant_id, sku, name, category, unit_price, unit_cost, is_active) VALUES
    (1, 'acme_global',   'ACM-PRO-01', 'Sentinel Analytics Suite', 'Analytics', 1200.00, 180.00, 1),
    (2, 'nordic_retail', 'NR-HOME-01', 'Birch Table Lamp',         'Hardware',   149.00,  62.00, 1)
ON CONFLICT DO NOTHING;

INSERT INTO inventory (id, tenant_id, product_id, warehouse_region, quantity_on_hand, reorder_level, last_restocked_at) VALUES
    (1, 'acme_global',   1, 'North America', 500, 50, '2026-05-01'),
    (2, 'nordic_retail', 2, 'Europe',         32, 60, '2026-04-20')
ON CONFLICT DO NOTHING;

INSERT INTO orders (id, tenant_id, customer_id, employee_id, order_date, status, region, currency, discount_pct, total_amount) VALUES
    (1, 'acme_global',   1, 1, '2026-06-15', 'completed', 'North America', 'USD', 0.00, 2400.00),
    (2, 'nordic_retail', 2, 2, '2026-06-16', 'completed', 'Europe',        'EUR', 0.00,  745.00)
ON CONFLICT DO NOTHING;

INSERT INTO order_items (id, tenant_id, order_id, product_id, quantity, unit_price, discount_amount, line_total) VALUES
    (1, 'acme_global',   1, 1, 2, 1200.00, 0.00, 2400.00),
    (2, 'nordic_retail', 2, 2, 5,  149.00, 0.00,  745.00)
ON CONFLICT DO NOTHING;

INSERT INTO sales (id, tenant_id, order_id, product_id, department_id, sale_date, region, channel, revenue, cost, profit) VALUES
    (1, 'acme_global',   1, 1, 2, '2026-06-15', 'North America', 'Direct', 2400.00, 360.00, 2040.00),
    (2, 'nordic_retail', 2, 2, 3, '2026-06-16', 'Europe',        'Online',  745.00, 310.00,  435.00)
ON CONFLICT DO NOTHING;

INSERT INTO payments (id, tenant_id, order_id, payment_date, amount, method, status, card_last4) VALUES
    (1, 'acme_global',   1, '2026-06-15', 2400.00, 'wire', 'paid', NULL),
    (2, 'nordic_retail', 2, '2026-06-16',  745.00, 'card', 'paid', '0000')
ON CONFLICT DO NOTHING;

SELECT setval(pg_get_serial_sequence('departments', 'id'), COALESCE((SELECT MAX(id) FROM departments), 1), true);
SELECT setval(pg_get_serial_sequence('employees', 'id'),   COALESCE((SELECT MAX(id) FROM employees), 1), true);
SELECT setval(pg_get_serial_sequence('customers', 'id'),   COALESCE((SELECT MAX(id) FROM customers), 1), true);
SELECT setval(pg_get_serial_sequence('products', 'id'),    COALESCE((SELECT MAX(id) FROM products), 1), true);
SELECT setval(pg_get_serial_sequence('inventory', 'id'),   COALESCE((SELECT MAX(id) FROM inventory), 1), true);
SELECT setval(pg_get_serial_sequence('orders', 'id'),      COALESCE((SELECT MAX(id) FROM orders), 1), true);
SELECT setval(pg_get_serial_sequence('order_items', 'id'), COALESCE((SELECT MAX(id) FROM order_items), 1), true);
SELECT setval(pg_get_serial_sequence('sales', 'id'),       COALESCE((SELECT MAX(id) FROM sales), 1), true);
SELECT setval(pg_get_serial_sequence('payments', 'id'),    COALESCE((SELECT MAX(id) FROM payments), 1), true);

COMMIT;
