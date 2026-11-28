-- 销售事实保留商品明细粒度。统计订单数时对订单编号去重。
CREATE VIEW sales_fact AS
SELECT l.order_id,
       SUBSTR(l.order_date, 1, 7) AS month,
       l.category,
       CASE WHEN r.purchase_number = 1 THEN '新客首单' ELSE '老客订单' END AS buyer_type,
       l.net_cents / 100.0 AS net_sales,
       CASE WHEN l.net_cents > 0 THEN 1 ELSE 0 END AS positive_line
FROM paid_lines AS l
JOIN ranked_orders AS r ON r.order_id = l.order_id
WHERE l.order_date < (SELECT sales_end_exclusive FROM settings);

CREATE VIEW monthly_sales AS
SELECT month, ROUND(SUM(net_sales), 2) AS net_sales,
       COUNT(DISTINCT order_id) AS orders,
       ROUND(SUM(net_sales) / COUNT(DISTINCT order_id), 2) AS aov
FROM sales_fact
GROUP BY month;

-- 先按上期客单价计算订单量的影响，再按本期订单量计算客单价的影响。
CREATE VIEW month_drivers AS
WITH current_months AS (
    SELECT month, net_sales, orders, net_sales / orders AS exact_aov
    FROM monthly_sales
), compared AS (
    SELECT *,
           LAG(net_sales) OVER (ORDER BY month) AS previous_sales,
           LAG(orders) OVER (ORDER BY month) AS previous_orders,
           LAG(exact_aov) OVER (ORDER BY month) AS previous_aov
    FROM current_months
)
SELECT month, ROUND(net_sales - previous_sales, 2) AS sales_change,
       ROUND((orders - previous_orders) * previous_aov, 2) AS volume_effect,
       ROUND(orders * (exact_aov - previous_aov), 2) AS aov_effect
FROM compared
WHERE previous_orders IS NOT NULL;

-- 在同一月份之间对比各品类，变化金额可加总回整体变化金额。
CREATE VIEW category_drivers AS
WITH monthly_category AS (
    SELECT month, category, SUM(net_sales) AS net_sales
    FROM sales_fact
    GROUP BY month, category
), month_grid AS (
    SELECT m.month, c.category, COALESCE(s.net_sales, 0) AS net_sales
    FROM monthly_sales AS m
    CROSS JOIN (SELECT DISTINCT category FROM products) AS c
    LEFT JOIN monthly_category AS s ON s.month = m.month AND s.category = c.category
), compared AS (
    SELECT *, LAG(net_sales) OVER (PARTITION BY category ORDER BY month) AS previous_sales
    FROM month_grid
)
SELECT month, category, ROUND(net_sales - previous_sales, 2) AS sales_change
FROM compared
WHERE previous_sales IS NOT NULL;

CREATE VIEW buyer_drivers AS
WITH monthly_buyer AS (
    SELECT month, buyer_type, SUM(net_sales) AS net_sales
    FROM sales_fact
    GROUP BY month, buyer_type
), month_grid AS (
    SELECT m.month, b.buyer_type, COALESCE(s.net_sales, 0) AS net_sales
    FROM monthly_sales AS m
    CROSS JOIN (SELECT DISTINCT buyer_type FROM sales_fact) AS b
    LEFT JOIN monthly_buyer AS s ON s.month = m.month AND s.buyer_type = b.buyer_type
), compared AS (
    SELECT *, LAG(net_sales) OVER (PARTITION BY buyer_type ORDER BY month) AS previous_sales
    FROM month_grid
)
SELECT month, buyer_type, ROUND(net_sales - previous_sales, 2) AS sales_change
FROM compared
WHERE previous_sales IS NOT NULL;
