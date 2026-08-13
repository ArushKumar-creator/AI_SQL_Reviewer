{{ config(
    materialized='incremental',
    unique_key='order_id',
    incremental_strategy='merge'
) }}

SELECT *
FROM prod.raw.orders AS o
LEFT JOIN prod.raw.order_items AS i
    ON o.order_id = i.order_id
WHERE YEAR(o.created_at) = 2026

{% if is_incremental() %}
    AND o.created_at > (SELECT MAX(created_at) FROM {{ this }})
{% endif %}
