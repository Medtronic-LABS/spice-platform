#!/usr/bin/env python3
"""Sets up a fresh Metabase of the reports profile: the first admin user, the flat tables as a data source, and a few
starter questions. Run once, after `docker compose ... up`; it stops if Metabase is already set up.

Environment:
  METABASE_URL             default http://localhost:3000
  METABASE_ADMIN_EMAIL     the admin to create (required)
  METABASE_ADMIN_PASSWORD  its password, at least 12 characters (required)
  DATABASE_USERNAME / DATABASE_PASSWORD  the reports database login, default spice / spice

Standard library only.
"""
import json
import os
import sys
import time
import urllib.request

URL = os.environ.get("METABASE_URL", "http://localhost:3000").rstrip("/")

QUESTIONS = [
    ("Encounters by type", "bar",
     "select coalesce(encounter_type, 'unknown') as encounter_type, count(*) as encounters\n"
     "from flat.encounter_flat group by 1 order by 2 desc"),
    ("Patients by gender", "pie",
     "select coalesce(gender, 'unknown') as gender, count(*) as patients from flat.patient_flat group by 1"),
    ("Observations per month", "line",
     "select date_trunc('month', nullif(effective, '')::timestamptz)::date as month, count(*) as observations\n"
     "from flat.observation_flat group by 1 order by 1"),
    ("Encounters by facility", "bar",
     "select coalesce(o.name, 'unknown') as facility, count(*) as encounters\n"
     "from flat.encounter_flat e left join flat.organization_flat o on e.org_ref = 'Organization/' || o.id\n"
     "group by 1 order by 2 desc"),
]


def call(method, path, body=None, session=None):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["X-Metabase-Session"] = session
    req = urllib.request.Request(f"{URL}/api/{path}", method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=120) as r:
        text = r.read().decode()
        return json.loads(text) if text else {}


def need(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set")
    return value


def main():
    email, password = need("METABASE_ADMIN_EMAIL"), need("METABASE_ADMIN_PASSWORD")
    for _ in range(60):
        try:
            props = call("GET", "session/properties")
            break
        except OSError:
            time.sleep(5)
    else:
        sys.exit("Metabase did not answer")
    if not props.get("setup-token"):
        sys.exit("Metabase is already set up; nothing to do")
    result = call("POST", "setup", {
        "token": props["setup-token"],
        "user": {"first_name": "Reports", "last_name": "Admin", "email": email, "password": password},
        "prefs": {"site_name": "SPICE reports", "site_locale": "en", "allow_tracking": False},
    })
    session = result["id"]
    db = call("POST", "database", {
        "engine": "postgres", "name": "SPICE reports", "is_full_sync": True, "details": {
            "host": "postgres", "port": 5432, "dbname": "reports_db", "ssl": False,
            "user": os.environ.get("DATABASE_USERNAME", "spice"),
            "password": os.environ.get("DATABASE_PASSWORD", "spice")}}, session=session)
    collection = call("POST", "collection", {"name": "SPICE reports"}, session)
    for name, display, query in QUESTIONS:
        call("POST", "card", {"name": name, "display": display, "collection_id": collection["id"],
                              "visualization_settings": {},
                              "dataset_query": {"type": "native", "database": db["id"], "native": {"query": query}}},
             session)
    print(f"Metabase is ready at {URL}: {len(QUESTIONS)} questions in the collection 'SPICE reports'.")
    print("Tables appear after the first refresh; use 'Sync database schema now' in the admin settings if they are missing.")


if __name__ == "__main__":
    main()
