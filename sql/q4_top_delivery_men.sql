-- Q4. Top 3 delivery men per delivery city by delivered order count.
-- Break equal counts by success rate, fewer SLA breaches, then rider ID.

-- @part: q4 | Top 3 delivery men per delivery city
WITH city_riders AS (
    SELECT delivery_city,
           delivery_man_id,
           COUNT(*) FILTER (WHERE order_status = 'Delivery') AS delivered_order_count,
           AVG((order_status = 'Delivery')::int) AS success_rate,
           COUNT(*) FILTER (WHERE sla_breached) AS sla_breaches
    FROM vw_order_facts
    GROUP BY delivery_city, delivery_man_id
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY delivery_city
               ORDER BY delivered_order_count DESC, success_rate DESC,
                        sla_breaches ASC, delivery_man_id ASC
           ) AS rank
    FROM city_riders
)
SELECT r.delivery_city,
       r.delivery_man_id,
       dm.name AS delivery_man_name,
       r.delivered_order_count,
       r.rank
FROM ranked r
JOIN delivery_men dm ON dm.id = r.delivery_man_id
WHERE r.rank <= 3
ORDER BY r.delivery_city, r.rank;
