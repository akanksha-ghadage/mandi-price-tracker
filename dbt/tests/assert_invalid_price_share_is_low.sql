{{ config(severity='warn') }}

-- Warns if more than 5% of price reports have impossible prices (zero, or min above max).
-- A jump here usually means the source changed format.

select
    count(*) filter (where not is_valid_price)                   as invalid_rows,
    count(*)                                                     as all_rows,
    count(*) filter (where not is_valid_price) * 1.0 / count(*)  as invalid_share
from {{ ref('stg_mandi_prices') }}
having count(*) filter (where not is_valid_price) * 1.0 / count(*) > 0.05
