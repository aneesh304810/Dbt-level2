/*
    map_sei_to_advent_strategy (Level 2)
    Maps SEI strategy codes to Advent strategy codes and descriptions.
    Three-tier: Direct → Asset Class Default → Fallback
    Grain: one row per security_id
*/

with securities as (
    select * from {{ ref('stg_sei_securities') }}
),

asset_class_map as (
    select * from {{ ref('map_sei_to_advent_asset_class') }}
),

strategy_crosswalk as (
    select * from {{ ref('seed_strategy_crosswalk') }}
),

-- Tier 1: Direct strategy code match
direct_match as (
    select
        s.security_id,
        s.asset_class_code              as sei_asset_class_code,
        s.sub_asset_class_code          as sei_strategy_code,
        acm.advent_asset_class_code,
        sc.advent_strategy_code,
        sc.advent_strategy_desc,
        sc.mapping_priority,
        'DIRECT'                        as strategy_mapping_method
    from securities s
    inner join asset_class_map acm
        on s.asset_class_code = acm.sei_asset_class_code
    inner join strategy_crosswalk sc
        on s.sub_asset_class_code = sc.sei_strategy_code
),

-- Tier 2: Assign default strategy for the resolved asset class
unmatched as (
    select
        s.security_id,
        s.asset_class_code              as sei_asset_class_code,
        s.sub_asset_class_code          as sei_strategy_code,
        acm.advent_asset_class_code
    from securities s
    left join asset_class_map acm
        on s.asset_class_code = acm.sei_asset_class_code
    left join strategy_crosswalk sc
        on s.sub_asset_class_code = sc.sei_strategy_code
    where sc.sei_strategy_code is null
),

default_strategies as (
    select
        advent_asset_class_code,
        advent_strategy_code,
        advent_strategy_desc,
        mapping_priority,
        row_number() over (
            partition by advent_asset_class_code
            order by mapping_priority asc, advent_strategy_code asc
        ) as rn
    from strategy_crosswalk
),

default_match as (
    select
        u.security_id,
        u.sei_asset_class_code,
        u.sei_strategy_code,
        coalesce(u.advent_asset_class_code, 'OTHR')     as advent_asset_class_code,
        coalesce(ds.advent_strategy_code, 'OTHR_DEF')   as advent_strategy_code,
        coalesce(ds.advent_strategy_desc, 'Other - Unclassified')
                                                        as advent_strategy_desc,
        coalesce(ds.mapping_priority, 99)               as mapping_priority,
        case
            when ds.advent_strategy_code is not null then 'ASSET_CLASS_DEFAULT'
            else 'FALLBACK'
        end                                             as strategy_mapping_method
    from unmatched u
    left join default_strategies ds
        on u.advent_asset_class_code = ds.advent_asset_class_code
        and ds.rn = 1
),

combined as (
    select * from direct_match
    union all
    select * from default_match
),

final as (
    select
        security_id,
        sei_asset_class_code,
        sei_strategy_code,
        advent_asset_class_code,
        advent_strategy_code,
        advent_strategy_desc,
        strategy_mapping_method,
        mapping_priority,
        current_timestamp               as mapped_at
    from combined
    qualify row_number() over (
        partition by security_id
        order by mapping_priority asc
    ) = 1
)

select * from final
