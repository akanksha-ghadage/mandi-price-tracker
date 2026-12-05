-- One row per mandi, crop and day, with the numbers the app and the alerts use.
--
-- Design choices (good to explain in interviews):
--   * A mandi can report several varieties of one crop on the same day. We take the
--     median modal price across them, so one unusual variety doesn't swing the number.
--   * "Normal" for a mandi is the median of its own prices over the previous 30 days.
--     The median ignores one-off spikes better than the average does.
--   * An alert needs enough history (min_history_days), otherwise a mandi that reports
--     rarely would trigger alerts on noise.

with daily as (

    select
        market_id,
        commodity_id,
        price_date,
        median(modal_price)     as modal_price,
        min(min_price)          as min_price,
        max(max_price)          as max_price,
        count(*)                as varieties_reported
    from {{ ref('fct_daily_price') }}
    group by market_id, commodity_id, price_date

),

with_history as (

    select
        *,
        avg(modal_price) over last_7_days            as avg_price_7d,
        median(modal_price) over previous_30_days    as median_price_prev_30d,
        count(*) over previous_30_days               as days_reported_prev_30d
    from daily
    window
        last_7_days as (
            partition by market_id, commodity_id
            order by price_date
            range between interval 6 days preceding and current row
        ),
        previous_30_days as (
            partition by market_id, commodity_id
            order by price_date
            range between interval 30 days preceding and interval 1 day preceding
        )

),

scored as (

    select
        *,
        round(
            100.0 * (modal_price - median_price_prev_30d) / nullif(median_price_prev_30d, 0),
            1
        ) as pct_vs_prev_30d_median
    from with_history

)

select
    scored.price_date,
    scored.market_id,
    markets.state,
    markets.district,
    markets.market,
    scored.commodity_id,
    commodities.commodity,
    scored.modal_price,
    scored.min_price,
    scored.max_price,
    scored.varieties_reported,
    round(scored.avg_price_7d, 0)                   as avg_price_7d,
    scored.median_price_prev_30d,
    scored.days_reported_prev_30d,
    scored.pct_vs_prev_30d_median,
    coalesce(
        scored.days_reported_prev_30d >= {{ var('min_history_days') }}
        and abs(scored.pct_vs_prev_30d_median) >= {{ var('alert_threshold_pct') }},
        false
    )                                               as is_price_alert,
    case
        when scored.pct_vs_prev_30d_median > 0 then 'up'
        when scored.pct_vs_prev_30d_median < 0 then 'down'
        when scored.pct_vs_prev_30d_median = 0 then 'flat'
    end                                             as price_direction
from scored
inner join {{ ref('dim_market') }} as markets
    on scored.market_id = markets.market_id
inner join {{ ref('dim_commodity') }} as commodities
    on scored.commodity_id = commodities.commodity_id
