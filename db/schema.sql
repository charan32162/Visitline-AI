CREATE SCHEMA IF NOT EXISTS visitline;
SET search_path TO visitline;
CREATE TABLE IF NOT EXISTS customers (
 id int PRIMARY KEY, name text NOT NULL, do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians (name text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS visits (
 day date, customer int REFERENCES customers, original_tech text REFERENCES technicians,
 original_hour smallint, outcome text NOT NULL, PRIMARY KEY(day,customer)
);
CREATE TABLE IF NOT EXISTS waiting_list (
 day date, customer int REFERENCES customers, rank int NOT NULL, hours smallint[] NOT NULL,
 assigned boolean NOT NULL, PRIMARY KEY(day,customer), UNIQUE(day,rank)
);
CREATE TABLE IF NOT EXISTS call_responses (
 run_id uuid, day date NOT NULL, customer int, keypad text, reply text, question text,
 outcome text NOT NULL, reason text NOT NULL, PRIMARY KEY(run_id,customer),
 FOREIGN KEY(day,customer) REFERENCES visits
);
CREATE TABLE IF NOT EXISTS schedule (
 day date, tech text REFERENCES technicians, hour smallint CHECK(hour IN (9,11,14,16)),
 customer int NOT NULL, status text NOT NULL CHECK(status IN ('hold','ready')),
 PRIMARY KEY(day,tech,hour), UNIQUE(day,customer),
 FOREIGN KEY(day,customer) REFERENCES visits
);
CREATE TABLE IF NOT EXISTS audit_outbox (
 id text PRIMARY KEY, payload jsonb NOT NULL
);
