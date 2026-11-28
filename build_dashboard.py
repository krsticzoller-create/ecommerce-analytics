"""基于 SQLite 和导出结果生成可离线查看的 HTML 看板。"""

import csv
import json
import sqlite3
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

LESSONS = [
    ("查看原始表", "确认每张表的粒度",
     "订单表每行是一笔订单，明细表每行是一个订单行的某个版本。联表前先核对行数。",
     """
     SELECT 'customers' AS source, COUNT(*) AS rows FROM customers
     UNION ALL SELECT 'products', COUNT(*) FROM products
     UNION ALL SELECT 'orders', COUNT(*) FROM orders
     UNION ALL SELECT 'order_items', COUNT(*) FROM order_items;
     """),
    ("去掉重复版本", "保留每条明细的最新版本",
     "同一 line_id 可以有多个版本。用 ROW_NUMBER() 选 revision 最大的一行，并核对排除的旧记录数量。",
     """
     SELECT (SELECT COUNT(*) FROM order_items) AS raw_rows,
            (SELECT COUNT(*) FROM latest_lines) AS latest_rows,
            (SELECT COUNT(*) FROM order_items)
              - (SELECT COUNT(*) FROM latest_lines) AS discarded_rows;
     """),
    ("汇总月度指标", "看销售额、有效订单量和客单价",
     "按订单去重计数。取消订单和整单全额退款从有效订单中排除，部分退款从实付金额扣除。",
     """
     SELECT month, net_sales, orders, aov
     FROM monthly_sales
     ORDER BY month;
     """),
    ("拆解销售变化", "计算 6 月相对 5 月的变化",
     "先把订单量变化按上期客单价计价，再把客单价变化乘以本期订单量。两项合计等于销售额变化。",
     """
     SELECT month, sales_change, volume_effect, aov_effect
     FROM month_drivers
     WHERE month = '2025-06';
     """),
    ("计算 30 天复购", "先筛选观察期完整的用户",
     "每个用户只计一次。6 月有部分首购用户截至 7 月 15 日仍未观察满 30 天，因此要比较首购人数与分母。",
     """
     SELECT cohort_month, COUNT(*) AS first_users,
            SUM(eligible) AS eligible_users,
            SUM(repurchased) AS repeat_users,
            ROUND(100.0 * SUM(repurchased) / NULLIF(SUM(eligible), 0), 1)
                AS repeat_rate_pct
     FROM cohort_fact
     GROUP BY cohort_month ORDER BY cohort_month;
     """),
]


def load(name, types):
    with (RESULTS / f"{name}.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file)
        next(rows)
        return [[convert(value) for convert, value in zip(types, row)] for row in rows]


def main():
    data = {
        "sales": load("sales_fact", (str, str, str, str, float, int)),
        "drivers": load("month_drivers", (str, float, float, float)),
        "categoryDrivers": load("category_drivers", (str, str, float)),
        "buyerDrivers": load("buyer_drivers", (str, str, float)),
        "cohort": load("cohort_summary", (str, str, int, int, int)),
        "lessons": [],
    }
    with sqlite3.connect(RESULTS / "analysis.sqlite") as database:
        for label, title, note, source in LESSONS:
            sql = dedent(source).strip()
            query = database.execute(sql)
            data["lessons"].append({"label": label, "title": title, "note": note, "sql": sql,
                                    "headers": [column[0] for column in query.description],
                                    "rows": query.fetchall()})
    template = (ROOT / "dashboard.template.html").read_text(encoding="utf-8")
    stream = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (ROOT / "看板与SQL演示.html").write_text(template.replace("__DATA__", stream), encoding="utf-8")


if __name__ == "__main__":
    main()
