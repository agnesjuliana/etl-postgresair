import psycopg2
from config import DB_CONFIG, get_engine
from dim_flight    import load_dim_flight
from dim_aircraft  import load_dim_aircraft
from dim_route     import load_dim_route
from dim_date      import load_dim_date
from dim_passenger import load_dim_passenger
from fact_leakage  import load_fact_leakage


def main():
    print("Connecting to database...")
    # SQLAlchemy engine — used by pandas read_sql (avoids FutureWarning)
    engine = get_engine()
    # psycopg2 connection — used by execute_values for fast bulk inserts
    conn = psycopg2.connect(**DB_CONFIG)
    print(f"Connected to '{DB_CONFIG['dbname']}' on {DB_CONFIG['host']}:{DB_CONFIG['port']}\n")

    try:
        print("=== ETL Pipeline: Seat Revenue Leakage DWH ===\n")

        # Dimensions must be loaded before the fact table
        load_dim_flight(conn, engine)
        load_dim_aircraft(conn, engine)
        load_dim_route(conn, engine)
        load_dim_date(conn, engine)
        load_dim_passenger(conn, engine)

        # Fact table last (depends on all dimension surrogate keys)
        load_fact_leakage(conn, engine)

        print("\n=== ETL complete ===")

    except Exception as exc:
        conn.rollback()
        print(f"\n[ERROR] ETL failed: {exc}")
        raise
    finally:
        conn.close()
        engine.dispose()
        print("Connection closed.")


if __name__ == "__main__":
    main()
