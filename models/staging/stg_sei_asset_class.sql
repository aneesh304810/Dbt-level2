/*
    stg_sei_asset_class
    Normalize and flatten SEI asset class hierarchy via recursive CTE.
    Resolves every node to its top-level parent.
    Grain: one row per asset_class_code
*/

with source as (
    select * from {{ source('sei_raw', 'asset_classes') }}
),

cleaned as (
    select
        upper(trim(cast(asset_cls_code as varchar)))        as asset_class_code,
        trim(cast(asset_cls_name as varchar))               as asset_class_name,
        trim(cast(asset_cls_desc as varchar))               as asset_class_description,
        upper(trim(cast(parent_cls_code as varchar)))       as parent_class_code,
        cast(hierarchy_level as integer)                    as hierarchy_level,
        case
            when upper(trim(cast(is_active as varchar))) = 'Y' then true
            else false
        end                                                 as is_active
    from source
),

hierarchy as (
    -- Anchor: top-level classes (no parent)
    select
        asset_class_code,
        asset_class_name,
        asset_class_description,
        parent_class_code,
        hierarchy_level,
        is_active,
        asset_class_code        as top_level_code,
        asset_class_name        as top_level_name,
        asset_class_name        as hierarchy_path,
        1                       as resolved_depth
    from cleaned
    where parent_class_code is null
       or parent_class_code = ''

    union all

    -- Recursive: walk children up to root
    select
        c.asset_class_code,
        c.asset_class_name,
        c.asset_class_description,
        c.parent_class_code,
        c.hierarchy_level,
        c.is_active,
        h.top_level_code,
        h.top_level_name,
        h.hierarchy_path || ' > ' || c.asset_class_name,
        h.resolved_depth + 1
    from cleaned c
    inner join hierarchy h
        on c.parent_class_code = h.asset_class_code
)

select * from hierarchy
