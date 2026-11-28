"""将 CSV 装入 SQLite，运行 SQL，并导出用于核对和建模的结果。"""

import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "results"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, signup_date TEXT NOT NULL);
CREATE TABLE products (
    sku TEXT PRIMARY KEY, category TEXT NOT NULL, list_price_cents INTEGER NOT NULL
);
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers,
    order_date TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('paid', 'cancelled'))
);
CREATE TABLE order_items (
    line_id TEXT NOT NULL, revision INTEGER NOT NULL, order_id TEXT NOT NULL REFERENCES orders,
    sku TEXT NOT NULL REFERENCES products, quantity INTEGER NOT NULL CHECK (quantity > 0),
    gross_cents INTEGER NOT NULL CHECK (gross_cents >= 0),
    refund_cents INTEGER CHECK (refund_cents BETWEEN 0 AND gross_cents)
);
CREATE TABLE settings (snapshot_end TEXT NOT NULL, sales_end_exclusive TEXT NOT NULL);
INSERT INTO settings VALUES ('2025-07-15', '2025-07-01');
"""

EXPORTS = {
    "sales_fact": "month, order_id, category",
    "cohort_fact": "cohort_month, customer_id",
    "monthly_sales": "month",
    "month_drivers": "month",
    "category_drivers": "month, sales_change DESC, category",
    "buyer_drivers": "month, buyer_type",
    "cohort_summary": "cohort_month, first_category",
}


def load_csv(database, table, numeric_fields=()):
    with (RAW / f"{table}.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        rows = (tuple((int(row[key]) if row[key] else None) if key in numeric_fields
                      else row[key] for key in fields) for row in reader)
        placeholders = ", ".join("?" for _ in fields)
        database.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)


def export(database, view, order):
    query = database.execute(f"SELECT * FROM {view} ORDER BY {order}")
    with (RESULTS / f"{view}.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([column[0] for column in query.description])
        writer.writerows(query)


def main():
    RESULTS.mkdir(exist_ok=True)
    with sqlite3.connect(":memory:") as database:
        database.executescript(SCHEMA)
        load_csv(database, "customers")
        load_csv(database, "products", ("list_price_cents",))
        load_csv(database, "orders")
        load_csv(database, "order_items", ("revision", "quantity", "gross_cents", "refund_cents"))
        for script in sorted((ROOT / "sql").glob("*.sql")):
            database.executescript(script.read_text(encoding="utf-8"))

        for view, order in EXPORTS.items():
            export(database, view, order)

        audit = {
            "source_customers": "SELECT COUNT(*) FROM customers",
            "source_orders": "SELECT COUNT(*) FROM orders",
            "source_line_rows": "SELECT COUNT(*) FROM order_items",
            "distinct_lines": "SELECT COUNT(*) FROM latest_lines",
            "cancelled_orders": "SELECT COUNT(*) FROM orders WHERE status = 'cancelled'",
            "fully_refunded_orders": """
                SELECT COUNT(*) FROM (
                    SELECT order_id FROM paid_lines GROUP BY order_id HAVING SUM(net_cents) = 0
                )
            """,
            "sales_orders": "SELECT COUNT(DISTINCT order_id) FROM sales_fact",
            "sales_net": "SELECT ROUND(SUM(net_sales), 2) FROM sales_fact",
            "cohort_customers": "SELECT COUNT(*) FROM cohort_fact",
            "eligible_customers": "SELECT SUM(eligible) FROM cohort_fact",
            "repurchased_customers": "SELECT SUM(repurchased) FROM cohort_fact",
        }
        checks = {name: database.execute(sql).fetchone()[0] for name, sql in audit.items()}
        with sqlite3.connect(RESULTS / "analysis.sqlite") as target:
            database.backup(target)

    with (RESULTS / "audit.json").open("w", encoding="utf-8") as file:
        json.dump(checks, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
