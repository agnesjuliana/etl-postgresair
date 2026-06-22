import pandas as pd
from psycopg2.extras import execute_values
from config import SOURCE_SCHEMA, TARGET_SCHEMA

CHUNK_SIZE = 5_000


def _to_int(x):
    if x is None:
        return None
    try:
        if pd.isna(x):
            return None
    except (TypeError, ValueError):
        pass
    return int(x)


def _leakage_type(row):
    if row['is_boarded']:
        return 'boarded'
    if row['is_cancelled']:
        return 'cancellation'
    return 'no_show'


def _process_chunk(chunk, flight_map, aircraft_map, route_map, date_map, pass_map):
    """Transform one chunk: merge SKs + derive all fact columns. Returns list of tuples."""
    df = chunk.copy()

    # Datetime prep
    df['sched_dep']      = pd.to_datetime(df['scheduled_departure'], utc=True)
    df['actual_dep']     = pd.to_datetime(df['actual_departure'],    utc=True)
    df['scheduled_date'] = df['sched_dep'].dt.date

    # Merge surrogate keys
    df = df.merge(flight_map,   on='flight_id',    how='left')
    df = df.merge(aircraft_map, on='aircraft_code', how='left')
    df = df.merge(
        route_map,
        left_on=['departure_airport', 'arrival_airport'],
        right_on=['departure_airport_code', 'arrival_airport_code'],
        how='left',
    )
    df = df.merge(date_map, left_on='scheduled_date', right_on='full_date', how='left')
    df = df.merge(pass_map, on='passenger_id', how='left')

    # Derive fact columns
    df['is_boarded']   = df['is_boarded'].fillna(False).astype(bool)
    df['is_cancelled'] = df['status'] == 'Cancelled'
    df['is_noshow']    = ~df['is_boarded'] & ~df['is_cancelled']
    df['leakage_type'] = df.apply(_leakage_type, axis=1)

    df['revenue_at_risk'] = df['booking_price']
    df['actual_revenue']  = df.apply(
        lambda r: float(r['booking_price']) if r['is_boarded'] else 0.0, axis=1
    )
    df['revenue_leaked'] = df['revenue_at_risk'] - df['actual_revenue']

    df['delay_minutes'] = (df['actual_dep'] - df['sched_dep']).dt.total_seconds() / 60
    df.loc[df['is_cancelled'], 'delay_minutes'] = None

    records = []
    for _, row in df.iterrows():
        records.append((
            _to_int(row['booking_leg_id']),
            _to_int(row['flight_sk']),
            _to_int(row['aircraft_sk']),
            _to_int(row['route_sk']),
            _to_int(row['date_sk']),
            _to_int(row['passenger_sk']),
            None if pd.isna(row['booking_price'])   else float(row['booking_price']),
            bool(row['is_boarded']),
            bool(row['is_cancelled']),
            bool(row['is_noshow']),
            row['leakage_type'],
            None if pd.isna(row['revenue_at_risk']) else float(row['revenue_at_risk']),
            None if pd.isna(row['actual_revenue'])  else float(row['actual_revenue']),
            None if pd.isna(row['revenue_leaked'])  else float(row['revenue_leaked']),
            None if pd.isna(row['delay_minutes'])   else float(row['delay_minutes']),
        ))
    return records


def load_fact_leakage(conn, engine):
    print("Loading fact_seat_revenue_leakage...")

    # ── 1. Load SK maps once — these are small, safe to hold in memory ────────
    print("  [1/3] Loading surrogate key maps from DWH dimensions...", flush=True)
    flight_map   = pd.read_sql(f"SELECT flight_id, flight_sk FROM {TARGET_SCHEMA}.dim_flight", engine)
    aircraft_map = pd.read_sql(f"SELECT aircraft_code, aircraft_sk FROM {TARGET_SCHEMA}.dim_aircraft", engine)
    route_map    = pd.read_sql(
        f"SELECT departure_airport_code, arrival_airport_code, route_sk FROM {TARGET_SCHEMA}.dim_route", engine)
    date_map     = pd.read_sql(f"SELECT full_date, date_sk FROM {TARGET_SCHEMA}.dim_date", engine)
    pass_map     = pd.read_sql(f"SELECT passenger_id, passenger_sk FROM {TARGET_SCHEMA}.dim_passenger", engine)
    date_map['full_date'] = pd.to_datetime(date_map['full_date']).dt.date
    print(f"  [1/3] done. flights={len(flight_map)}, aircraft={len(aircraft_map)}, "
          f"routes={len(route_map)}, dates={len(date_map)}, passengers={len(pass_map)}", flush=True)

    # ── 2. Stream source in chunks — avoids loading all rows into RAM ─────────
    print(f"  [2/3] Streaming source query in chunks of {CHUNK_SIZE:,}...", flush=True)

    source_query = f"""
        SELECT
            bl.booking_leg_id,
            bl.flight_id,
            b.price                             AS booking_price,
            f.status,
            f.scheduled_departure,
            f.actual_departure,
            f.departure_airport,
            f.arrival_airport,
            f.aircraft_code,
            p.passenger_id,
            (bp.pass_id IS NOT NULL)            AS is_boarded
        FROM      {SOURCE_SCHEMA}.booking_leg   bl
        JOIN      {SOURCE_SCHEMA}.booking        b  ON  b.booking_id     = bl.booking_id
        JOIN      {SOURCE_SCHEMA}.flight         f  ON  f.flight_id      = bl.flight_id
        JOIN      {SOURCE_SCHEMA}.passenger      p  ON  p.booking_id     = bl.booking_id
        LEFT JOIN {SOURCE_SCHEMA}.boarding_pass  bp ON  bp.booking_leg_id = bl.booking_leg_id
                                                    AND bp.passenger_id   = p.passenger_id
    """

    total_inserted = 0
    insert_sql = f"""
        INSERT INTO {TARGET_SCHEMA}.fact_seat_revenue_leakage
            (booking_leg_id,
             flight_sk, aircraft_sk, route_sk, date_sk, passenger_sk,
             booking_price, is_boarded, is_cancelled, is_noshow, leakage_type,
             revenue_at_risk, actual_revenue, revenue_leaked, delay_minutes)
        VALUES %s
        ON CONFLICT (booking_leg_id, passenger_sk) DO NOTHING
    """

    for chunk_num, chunk in enumerate(pd.read_sql(source_query, engine, chunksize=CHUNK_SIZE), start=1):
        print(f"    chunk {chunk_num}: {len(chunk):,} rows read — transforming...", flush=True)
        records = _process_chunk(chunk, flight_map, aircraft_map, route_map, date_map, pass_map)

        with conn.cursor() as cur:
            execute_values(cur, insert_sql, records)
        conn.commit()

        total_inserted += len(records)
        print(f"    chunk {chunk_num}: inserted. Running total = {total_inserted:,}", flush=True)

    print(f"  [2/3] done. All chunks processed.", flush=True)

    # ── 3. Summary ────────────────────────────────────────────────────────────
    print("  [3/3] Verifying row count in target...", flush=True)
    result = pd.read_sql(
        f"SELECT COUNT(*) AS cnt FROM {TARGET_SCHEMA}.fact_seat_revenue_leakage", engine)
    print(f"  [3/3] done. Total rows in fact table: {result['cnt'][0]:,}", flush=True)

    print(f"Loading fact_seat_revenue_leakage... done. {total_inserted:,} rows inserted.\n")
