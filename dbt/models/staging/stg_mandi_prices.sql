-- One clean row per price report.
--
-- Problems found while exploring the API (Dec 2026) and fixed here:
--   * names carry stray spaces, e.g. 'APMC Vaijpur ' and 'Pune(Khadiki) '
--   * prices are text in older history rows
--   * places get renamed: 'Kerala' became 'Keralam', 'Ahmednagar' became 'Ahilyanagar'.
--     The seeds state_name_map and district_name_map map old names to new ones,
--     so a mandi's history doesn't split in two.
--   * the same report can be loaded twice, or arrive from both datasets: keep the latest load
--   * some rows have impossible prices (zero, or min above max). They are kept here but
--     marked is_valid_price = false, and the marts leave them out.

with source as (

    select * from {{ source('raw', 'mandi_prices') }}

),

cleaned as (

    select
        try_strptime(trim(arrival_date), '%d/%m/%Y')::date      as price_date,
        regexp_replace(trim(state), '\s+', ' ', 'g')             as source_state,
        regexp_replace(trim(district), '\s+', ' ', 'g')          as source_district,
        regexp_replace(trim(market), '\s+', ' ', 'g')            as market,
        regexp_replace(trim(commodity), '\s+', ' ', 'g')         as commodity,
        coalesce(nullif(trim(variety), ''), 'Unknown')           as variety,
        coalesce(nullif(trim(grade), ''), 'Unknown')             as grade,
        try_cast(nullif(trim(min_price), '') as double)          as min_price,
        try_cast(nullif(trim(max_price), '') as double)          as max_price,
        try_cast(nullif(trim(modal_price), '') as double)        as modal_price,
        source_dataset,
        loaded_at
    from source

),

renamed as (

    select
        cleaned.* exclude (source_state, source_district),
        coalesce(state_map.state, cleaned.source_state)                as state,
        coalesce(district_map.district, cleaned.source_district)       as district
    from cleaned
    left join {{ ref('state_name_map') }} as state_map
        on cleaned.source_state = state_map.source_state
    left join {{ ref('district_name_map') }} as district_map
        on coalesce(state_map.state, cleaned.source_state) = district_map.state
        and cleaned.source_district = district_map.source_district

),

deduplicated as (

    select
        *,
        row_number() over (
            partition by price_date, state, district, market, commodity, variety, grade
            order by loaded_at desc, source_dataset = 'current' desc
        ) as row_num
    from renamed
    where price_date is not null

)

select
    price_date,
    state,
    district,
    market,
    commodity,
    variety,
    grade,
    min_price,
    max_price,
    modal_price,
    coalesce(
        modal_price > 0
        and min_price <= modal_price
        and modal_price <= max_price,
        false
    )                                   as is_valid_price,
    source_dataset,
    loaded_at
from deduplicated
where row_num = 1
