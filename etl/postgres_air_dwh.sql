-- ============================================================
-- postgres_air_dwh.sql
-- Run this manually in your DB manager BEFORE running the ETL.
-- Creates schema postgres_air_dwh and all star schema tables.
-- ============================================================

CREATE SCHEMA IF NOT EXISTS postgres_air_dwh;

-- ────────────────────────────────────────────────────────────
-- DIMENSION: dim_flight
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.dim_flight (
    flight_sk           SERIAL PRIMARY KEY,
    flight_id           INT     NOT NULL,
    flight_no           TEXT,
    status              TEXT,
    scheduled_departure TIMESTAMP WITH TIME ZONE,
    scheduled_arrival   TIMESTAMP WITH TIME ZONE,
    actual_departure    TIMESTAMP WITH TIME ZONE,
    actual_arrival      TIMESTAMP WITH TIME ZONE,
    CONSTRAINT uq_dim_flight_id UNIQUE (flight_id)
);

-- ────────────────────────────────────────────────────────────
-- DIMENSION: dim_aircraft
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.dim_aircraft (
    aircraft_sk   SERIAL PRIMARY KEY,
    aircraft_code TEXT    NOT NULL,
    model         TEXT,
    range_km      NUMERIC,
    seat_class    INT,
    velocity      NUMERIC,
    CONSTRAINT uq_dim_aircraft_code UNIQUE (aircraft_code)
);

-- ────────────────────────────────────────────────────────────
-- DIMENSION: dim_route
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.dim_route (
    route_sk                SERIAL PRIMARY KEY,
    departure_airport_code  TEXT,
    departure_city          TEXT,
    departure_continent     TEXT,
    departure_country       TEXT,
    arrival_airport_code    TEXT,
    arrival_city            TEXT,
    arrival_continent       TEXT,
    arrival_country         TEXT,
    is_international        BOOLEAN,
    route_type              TEXT,
    CONSTRAINT uq_dim_route UNIQUE (departure_airport_code, arrival_airport_code)
);

-- ────────────────────────────────────────────────────────────
-- DIMENSION: dim_date
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.dim_date (
    date_sk     SERIAL PRIMARY KEY,
    full_date   DATE    NOT NULL,
    day         INT,
    month       INT,
    quarter     INT,
    year        INT,
    day_of_week TEXT,
    is_weekend  BOOLEAN,
    CONSTRAINT uq_dim_date UNIQUE (full_date)
);

-- ────────────────────────────────────────────────────────────
-- DIMENSION: dim_passenger
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.dim_passenger (
    passenger_sk      SERIAL PRIMARY KEY,
    passenger_id      INT     NOT NULL,
    full_name         TEXT,
    age               INT,
    age_group         TEXT,
    is_frequent_flyer BOOLEAN,
    ff_level          INT,
    ff_award_points   INT,
    has_precheck      BOOLEAN,
    CONSTRAINT uq_dim_passenger_id UNIQUE (passenger_id)
);

-- ────────────────────────────────────────────────────────────
-- FACT: fact_seat_revenue_leakage
-- Grain: 1 row = 1 passenger on 1 booking_leg (flight segment)
-- ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS postgres_air_dwh.fact_seat_revenue_leakage (
    leakage_sk      SERIAL  PRIMARY KEY,
    booking_leg_id  INT     NOT NULL,
    flight_sk       INT     REFERENCES postgres_air_dwh.dim_flight(flight_sk),
    aircraft_sk     INT     REFERENCES postgres_air_dwh.dim_aircraft(aircraft_sk),
    route_sk        INT     REFERENCES postgres_air_dwh.dim_route(route_sk),
    date_sk         INT     REFERENCES postgres_air_dwh.dim_date(date_sk),
    passenger_sk    INT     REFERENCES postgres_air_dwh.dim_passenger(passenger_sk),
    booking_price   NUMERIC,
    is_boarded      BOOLEAN,
    is_cancelled    BOOLEAN,
    is_noshow       BOOLEAN,
    leakage_type    TEXT,
    revenue_at_risk NUMERIC,
    actual_revenue  NUMERIC,
    revenue_leaked  NUMERIC,
    delay_minutes   NUMERIC,
    CONSTRAINT uq_fact_booking_leg_passenger UNIQUE (booking_leg_id, passenger_sk)
);
