-- Fails if the fact table has two rows for the same mandi, crop, variety, grade and day.

select
    market_id,
    commodity_id,
    variety,
    grade,
    price_date,
    count(*) as copies
from {{ ref('fct_daily_price') }}
group by market_id, commodity_id, variety, grade, price_date
having count(*) > 1
