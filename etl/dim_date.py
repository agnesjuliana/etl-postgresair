import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA


def load_dim_date(conn, engine):
    print("Loading dim_date...", end=" ", flush=True)

    # One row per distinct flight departure date (normalised to UTC date)
    df = pd.read_sql(f"""
        SELECT DISTINCT
            DATE(scheduled_departure AT TIME ZONE 'UTC') AS full_date
        FROM {SOURCE_SCHEMA}.flight
        WHERE scheduled_departure IS NOT NULL
        ORDER BY 1
    """, engine)

    df['full_date'] = pd.to_datetime(df['full_date'])

    # Derive all date attributes in Python
    df['day']         = df['full_date'].dt.day.astype(int)
    df['month']       = df['full_date'].dt.month.astype(int)
    df['quarter']     = df['full_date'].dt.quarter.astype(int)
    df['year']        = df['full_date'].dt.year.astype(int)
    df['day_of_week'] = df['full_date'].dt.day_name()
    df['is_weekend']  = df['full_date'].dt.dayofweek >= 5
    # Convert to Python date so psycopg2 maps it to PostgreSQL DATE
    df['full_date']   = df['full_date'].dt.date

    output_cols = ['full_date', 'day', 'month', 'quarter', 'year', 'day_of_week', 'is_weekend']
    df_out = df[output_cols].astype(object).where(pd.notnull(df[output_cols]), None)
    records = [tuple(row) for row in df_out.itertuples(index=False)]

    with conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO {TARGET_SCHEMA}.dim_date
                (full_date, day, month, quarter, year, day_of_week, is_weekend)
            VALUES %s
            ON CONFLICT (full_date) DO NOTHING
        """, records)
    conn.commit()

    print(f"done. {len(records)} rows inserted.")
