-- One row per crop.

select
    md5(commodity)                                                      as commodity_id,
    commodity,
    count(distinct state || '|' || district || '|' || market)           as mandis_reporting,
    min(price_date)                                                     as first_reported,
    max(price_date)                                                     as last_reported
from {{ ref('stg_mandi_prices') }}
where is_valid_price
group by commodity
