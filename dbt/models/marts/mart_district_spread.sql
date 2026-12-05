-- For each district, crop and day: how far apart are prices between mandis?
-- This is the "sell at a better mandi" opportunity the app and the write-up are about.
-- Only districts where at least two mandis reported that day.

select
    price_date,
    state,
    district,
    commodity,
    count(*)                                    as mandis_reporting,
    max(modal_price)                            as best_price,
    arg_max(market, modal_price)                as best_market,
    min(modal_price)                            as lowest_price,
    arg_min(market, modal_price)                as lowest_market,
    max(modal_price) - min(modal_price)         as price_gap,
    round(
        100.0 * (max(modal_price) - min(modal_price)) / nullif(min(modal_price), 0),
        1
    )                                           as price_gap_pct
from {{ ref('mart_price_signals') }}
group by price_date, state, district, commodity
having count(*) >= 2
