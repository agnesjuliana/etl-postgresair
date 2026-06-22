import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA


def load_dim_aircraft(conn, engine):
    print("Loading dim_aircraft...", end=" ", flush=True)

    # 'range' and 'class' are reserved words — must be quoted in SQL
    df = pd.read_sql(f"""
        SELECT
            code       AS aircraft_code,
            model,
            "range"    AS range_km,
            "class"    AS seat_class,
            velocity
        FROM {SOURCE_SCHEMA}.aircraft
    """, engine)

    df_out = df.astype(object).where(pd.notnull(df), None)
    records = [tuple(row) for row in df_out.itertuples(index=False)]

    with conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO {TARGET_SCHEMA}.dim_aircraft
                (aircraft_code, model, range_km, seat_class, velocity)
            VALUES %s
            ON CONFLICT (aircraft_code) DO NOTHING
        """, records)
    conn.commit()

    print(f"done. {len(records)} rows inserted.")
