import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA


def load_dim_route(conn, engine):
    print("Loading dim_route...", end=" ", flush=True)

    # Distinct (departure, arrival) pairs enriched with airport metadata
    df = pd.read_sql(f"""
        SELECT DISTINCT
            f.departure_airport  AS departure_airport_code,
            da.city              AS departure_city,
            da.continent         AS departure_continent,
            da.iso_country       AS departure_country,
            f.arrival_airport    AS arrival_airport_code,
            aa.city              AS arrival_city,
            aa.continent         AS arrival_continent,
            aa.iso_country       AS arrival_country
        FROM {SOURCE_SCHEMA}.flight   f
        JOIN {SOURCE_SCHEMA}.airport  da ON da.airport_code = f.departure_airport
        JOIN {SOURCE_SCHEMA}.airport  aa ON aa.airport_code = f.arrival_airport
    """, engine)

    # Derive route classification in Python
    df['is_international'] = df['departure_country'] != df['arrival_country']
    df['route_type'] = df['is_international'].map({True: 'international', False: 'domestic'})

    output_cols = [
        'departure_airport_code', 'departure_city', 'departure_continent', 'departure_country',
        'arrival_airport_code',   'arrival_city',   'arrival_continent',   'arrival_country',
        'is_international', 'route_type',
    ]
    df_out = df[output_cols].astype(object).where(pd.notnull(df[output_cols]), None)
    records = [tuple(row) for row in df_out.itertuples(index=False)]

    with conn.cursor() as cur:
        execute_values(cur, f"""
            INSERT INTO {TARGET_SCHEMA}.dim_route
                (departure_airport_code, departure_city, departure_continent, departure_country,
                 arrival_airport_code,   arrival_city,   arrival_continent,   arrival_country,
                 is_international, route_type)
            VALUES %s
            ON CONFLICT (departure_airport_code, arrival_airport_code) DO NOTHING
        """, records)
    conn.commit()

    print(f"done. {len(records)} rows inserted.")
