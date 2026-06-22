import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA


def load_dim_flight(conn, engine):
    print("Loading dim_flight...", end=" ", flush=True)

    df = pd.read_sql(f"""
        SELECT
            flight_id,
            flight_no,
            status,
            scheduled_departure,
            scheduled_arrival,
            actual_departure,
            actual_arrival
        FROM {SOURCE_SCHEMA}.flight
    """, engine)

    # Convert all columns to object dtype so NaN/NaT → None (SQL NULL)
    df_out = df.astype(object).where(pd.notnull(df), None)
    records = [tuple(row) for row in df_out.itertuples(index=False)]

    with conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO {TARGET_SCHEMA}.dim_flight
                (flight_id, flight_no, status,
                 scheduled_departure, scheduled_arrival,
                 actual_departure,    actual_arrival)
            VALUES %s
            ON CONFLICT (flight_id) DO NOTHING
        """, records)
    conn.commit()

    print(f"done. {len(records)} rows inserted.")
