{{ config(severity='warn') }}

-- Warns if the newest price is more than 3 days old: the daily load may have stopped.

select max(price_date) as latest_price_date
from {{ ref('stg_mandi_prices') }}
having max(price_date) < current_date - 3
