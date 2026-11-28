"""生成可复现的模拟电商数据。运行会重写 data/raw 中的四张源表。"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

RAW = Path(__file__).resolve().parent / "data" / "raw"
END = date(2025, 7, 15)
CATEGORIES = ("家居", "美妆", "零食", "数码配件")
PRICES = ((6900, 12900, 18900), (3900, 7900, 11900),
          (1900, 3500, 5900), (4900, 9900, 15900))


def save(filename, fields, rows):
    with (RAW / filename).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    randomizer = random.Random(250715)
    products = [(f"P{group + 1:02}{sku + 1:02}", name, price)
                for group, name in enumerate(CATEGORIES)
                for sku, price in enumerate(PRICES[group])]
    customers, orders, items = [], [], []

    def add_order(customer, day, category, status="paid", full_refund=False):
        order_id = f"O{len(orders) + 1:05}"
        orders.append((order_id, customer, day.isoformat(), status))
        for position in range(1, randomizer.choices((2, 3, 4), (60, 31, 9))[0]):
            group = category
            if position > 1 and not full_refund and randomizer.random() < 0.3:
                group = randomizer.randrange(len(CATEGORIES))
            sku, _, price = products[group * 3 + randomizer.randrange(3)]
            quantity = randomizer.choices((1, 2, 3), (77, 20, 3))[0]
            gross = quantity * price
            refund = (gross if full_refund else
                      gross // 4 if status == "paid" and randomizer.random() < 0.08 else 0)
            row = (f"{order_id}-{position}", 1, order_id, sku, quantity,
                   gross if status == "paid" else 0, refund or "")
            items.append(row)
            if status == "paid" and randomizer.random() < 0.023:
                # 同一明细的旧快照没有最新退款。SQL 应保留最大版本。
                items.append((row[0], 0, *row[2:6], ""))

    for month, new_count in enumerate((148, 152, 161, 174, 181, 254, 91), 1):
        start = date(2025, month, 1)
        last = min((date(2025, month + 1, 1) - start).days, (END - start).days + 1)
        weights = (50, 13, 22, 15) if month == 6 else (23, 21, 35, 21)
        for _ in range(new_count):
            customer = f"C{len(customers) + 1:05}"
            first = start + timedelta(days=randomizer.randrange(last))
            group = randomizer.choices(range(4), weights)[0]
            signup = first - timedelta(days=randomizer.randrange(1, 20))
            customers.append((customer, signup.isoformat()))
            if randomizer.random() < 0.07:
                add_order(customer, first, group, status="cancelled")
            if randomizer.random() < 0.05:
                add_order(customer, first, group, full_refund=True)
            add_order(customer, first, group)
            if randomizer.random() < (0.24, 0.41, 0.49, 0.19)[group]:
                next_day = first + timedelta(days=randomizer.randint(3, 30))
                if next_day <= END:
                    add_order(customer, next_day, group)
            if randomizer.random() < 0.29:
                later = first + timedelta(days=randomizer.randint(31, 92))
                if later <= END:
                    add_order(customer, later, randomizer.randrange(4))

    randomizer.shuffle(items)
    save("customers.csv", ("customer_id", "signup_date"), customers)
    save("products.csv", ("sku", "category", "list_price_cents"), products)
    save("orders.csv", ("order_id", "customer_id", "order_date", "status"), orders)
    save("order_items.csv", ("line_id", "revision", "order_id", "sku", "quantity",
                            "gross_cents", "refund_cents"), items)


if __name__ == "__main__":
    main()
