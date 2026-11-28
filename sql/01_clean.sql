-- 明细表每行代表一个订单行的一次快照。rowid 仅用于同版本时的稳定排序。
CREATE VIEW latest_lines AS
WITH ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY line_id ORDER BY revision DESC, rowid DESC
           ) AS version_rank
    FROM order_items
)
SELECT line_id, order_id, sku, quantity, gross_cents,
       COALESCE(refund_cents, 0) AS refund_cents
FROM ranked
WHERE version_rank = 1;

CREATE VIEW paid_lines AS
SELECT o.order_id, o.customer_id, o.order_date, l.line_id, p.category,
       l.gross_cents, l.refund_cents, l.gross_cents - l.refund_cents AS net_cents
FROM latest_lines AS l
JOIN orders AS o ON o.order_id = l.order_id
JOIN products AS p ON p.sku = l.sku
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE o.status = 'paid' AND o.order_date <= (
    SELECT snapshot_end FROM settings
);

-- 先按订单汇总，整单净额大于 0 才纳入有效订单和首购计算。
CREATE VIEW valid_orders AS
SELECT order_id, customer_id, order_date, SUM(net_cents) AS net_cents
FROM paid_lines
GROUP BY order_id, customer_id, order_date
HAVING SUM(net_cents) > 0;

CREATE VIEW ranked_orders AS
SELECT *,
       ROW_NUMBER() OVER (
           PARTITION BY customer_id ORDER BY order_date, order_id
       ) AS purchase_number
FROM valid_orders;
