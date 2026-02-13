/*
    stg_sei_securities
    Normalize raw SEI securities: rename fields, cast types, clean codes.
    Grain: one row per security (security_id)
*/

with source as (
    select * from {{ source('sei_raw', 'securities') }}
),

cleaned as (
    select
        cast(sec_id as varchar(50))                         as security_id,
        upper(trim(cast(cusip_num as varchar)))             as cusip,
        upper(trim(cast(isin_code as varchar)))             as isin,
        upper(trim(cast(sedol_code as varchar)))            as sedol,
        upper(trim(cast(ticker_sym as varchar)))            as ticker,
        trim(cast(sec_name as varchar))                     as security_name,
        trim(coalesce(cast(sec_desc as varchar), cast(sec_name as varchar)))
                                                            as security_description,
        trim(cast(issuer_name as varchar))                  as issuer,
        upper(trim(cast(sec_type_code as varchar)))         as security_type_code,
        upper(trim(cast(asset_cls_code as varchar)))        as asset_class_code,
        upper(trim(cast(sub_asset_cls_code as varchar)))    as sub_asset_class_code,
        upper(trim(cast(sector_code as varchar)))           as sector_code,
        upper(trim(cast(currency_code as varchar)))         as currency_iso,
        upper(trim(cast(country_code as varchar)))          as country_iso,
        cast(maturity_dt as date)                           as maturity_date,
        cast(coupon_rate as decimal(10, 6))                 as coupon_rate,
        cast(price_amt as decimal(18, 6))                   as latest_price,
        cast(price_dt as date)                              as price_date,
        cast(mkt_cap_amt as decimal(20, 2))                 as market_cap,
        case
            when upper(trim(cast(status_flag as varchar))) = 'A' then true
            when upper(trim(cast(status_flag as varchar))) = 'I' then false
            else null
        end                                                 as is_active,
        cast(create_ts as timestamp)                        as created_at,
        cast(modify_ts as timestamp)                        as updated_at
    from source
)

select * from cleaned
