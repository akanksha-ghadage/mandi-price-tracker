-- Fails if a day's price sits outside that day's min-max range.

select *
from {{ ref('mart_price_signals') }}
where modal_price < min_price
   or modal_price > max_price
