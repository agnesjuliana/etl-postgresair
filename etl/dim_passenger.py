import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA


def _age_group(age):
    if pd.isna(age):
        return None
    if age < 18:
        return 'child'
    if age > 60:
        return 'senior'
    return 'adult'


def load_dim_passenger(conn, engine):
    print("Loading dim_passenger...")

    print("  [1/4] Querying source (passenger + account + frequent_flyer + boarding_pass)...", flush=True)
    df = pd.read_sql(f"""
        SELECT
            p.passenger_id,
            p.first_name || ' ' || p.last_name          AS full_name,
            p.age,
            (a.frequent_flyer_id IS NOT NULL)            AS is_frequent_flyer,
            ff.level                                     AS ff_level,
            ff.award_points                              AS ff_award_points,
            COALESCE(BOOL_OR(bp.precheck), FALSE)        AS has_precheck
        FROM {SOURCE_SCHEMA}.passenger       p
        LEFT JOIN {SOURCE_SCHEMA}.account        a  ON  a.account_id         = p.account_id
        LEFT JOIN {SOURCE_SCHEMA}.frequent_flyer ff ON ff.frequent_flyer_id  = a.frequent_flyer_id
        LEFT JOIN {SOURCE_SCHEMA}.boarding_pass  bp ON bp.passenger_id       = p.passenger_id
        GROUP BY
            p.passenger_id, p.first_name, p.last_name, p.age,
            a.frequent_flyer_id, ff.level, ff.award_points
    """, engine)
    print(f"  [1/4] done. {len(df)} passengers fetched.", flush=True)

    print("  [2/4] Deriving age_group...", flush=True)
    df['age_group'] = df['age'].apply(_age_group)
    print(f"  [2/4] done. age_group distribution: { df['age_group'].value_counts().to_dict() }", flush=True)

    print("  [3/4] Preparing records...", flush=True)
    output_cols = [
        'passenger_id', 'full_name', 'age', 'age_group',
        'is_frequent_flyer', 'ff_level', 'ff_award_points', 'has_precheck',
    ]
    df_out = df[output_cols].astype(object).where(pd.notnull(df[output_cols]), None)
    records = [tuple(row) for row in df_out.itertuples(index=False)]
    print(f"  [3/4] done. {len(records)} records ready.", flush=True)

    print("  [4/4] Inserting into dim_passenger...", flush=True)
    with conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO {TARGET_SCHEMA}.dim_passenger
                (passenger_id, full_name, age, age_group,
                 is_frequent_flyer, ff_level, ff_award_points, has_precheck)
            VALUES %s
            ON CONFLICT (passenger_id) DO NOTHING
        """, records)
    conn.commit()
    print(f"  [4/4] done.", flush=True)

    print(f"Loading dim_passenger... done. {len(records)} rows inserted.\n")
