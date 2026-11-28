-- 每位首购用户只出现一行。多品类首单归到净销售额最高的品类。
CREATE VIEW cohort_fact AS
WITH category_totals AS (
    SELECT l.order_id, l.category, SUM(l.net_cents) AS category_net
    FROM paid_lines AS l
    JOIN ranked_orders AS r ON r.order_id = l.order_id
    WHERE r.purchase_number = 1
    GROUP BY l.order_id, l.category
), primary_category AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY order_id ORDER BY category_net DESC, category COLLATE BINARY
    ) AS category_rank
    FROM category_totals
), first_orders AS (
    SELECT r.customer_id, r.order_date AS first_date, c.category AS first_category
    FROM ranked_orders AS r
    JOIN primary_category AS c ON c.order_id = r.order_id AND c.category_rank = 1
    WHERE r.purchase_number = 1
      AND r.order_date < (SELECT sales_end_exclusive FROM settings)
), purchase_days AS (
    SELECT DISTINCT customer_id, order_date
    FROM valid_orders
), next_purchase_date AS (
    SELECT customer_id, order_date,
           LEAD(order_date) OVER (PARTITION BY customer_id ORDER BY order_date) AS next_date
    FROM purchase_days
)
SELECT f.customer_id, f.first_date, SUBSTR(f.first_date, 1, 7) AS cohort_month,
       f.first_category,
       CASE WHEN DATE(f.first_date, '+30 days') <= s.snapshot_end THEN 1 ELSE 0 END AS eligible,
       CASE WHEN DATE(f.first_date, '+30 days') <= s.snapshot_end THEN
           CASE WHEN p.next_date <= DATE(f.first_date, '+30 days') THEN 1 ELSE 0 END
       END AS repurchased
FROM first_orders AS f
JOIN next_purchase_date AS p ON p.customer_id = f.customer_id AND p.order_date = f.first_date
CROSS JOIN settings AS s;

CREATE VIEW cohort_summary AS
SELECT cohort_month, first_category, COUNT(*) AS first_customers,
       SUM(eligible) AS eligible_customers,
       COALESCE(SUM(repurchased), 0) AS repurchased_customers,
       1.0 * COALESCE(SUM(repurchased), 0) / NULLIF(SUM(eligible), 0) AS repurchase_rate
FROM cohort_fact
GROUP BY cohort_month, first_category;
