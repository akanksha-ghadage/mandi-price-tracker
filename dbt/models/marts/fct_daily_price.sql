-- One row per mandi, crop, variety, grade and day. Only rows with sensible prices.

select
    md5(state || '|' || district || '|' || market)     as market_id,
    md5(commodity)                                      as commodity_id,
    price_date,
    variety,
    grade,
    min_price,
    max_price,
    modal_price,
    source_dataset
from {{ ref('stg_mandi_prices') }}
where is_valid_price
