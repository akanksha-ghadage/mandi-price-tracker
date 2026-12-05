-- One row per mandi.

select
    md5(state || '|' || district || '|' || market)     as market_id,
    state,
    district,
    market,
    min(price_date)                                     as first_reported,
    max(price_date)                                     as last_reported,
    count(distinct price_date)                          as days_reported
from {{ ref('stg_mandi_prices') }}
where is_valid_price
group by state, district, market
