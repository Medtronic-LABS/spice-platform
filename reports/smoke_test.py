#!/usr/bin/env python3
"""Smoke test for the reports profile. Run it against a stack started with reports/compose.test.yaml:

  docker compose -f compose.yaml -f reports/compose.test.yaml --profile fhir --profile reports up -d --build
  python3 reports/smoke_test.py

It posts 10 synthetic resources to the FHIR server, runs a refresh, and checks the flat tables. It then updates one
Observation and deletes another through the FHIR API, refreshes again, and checks that both changes carried through.
Standard library only. Exits 1 if any check fails.

Environment:
  FHIR_URL         default http://localhost:8091/fhir
  REPORTS_COMPOSE  the compose command, default: docker compose -f compose.yaml -f reports/compose.test.yaml --profile fhir --profile reports
"""
import json
import os
import shlex
import subprocess
import sys
import urllib.request

FHIR = os.environ.get("FHIR_URL", "http://localhost:8091/fhir").rstrip("/")
COMPOSE = shlex.split(os.environ.get(
    "REPORTS_COMPOSE",
    "docker compose -f compose.yaml -f reports/compose.test.yaml --profile fhir --profile reports"))
BASE = "https://sample.example/identifier/"
failures = []


def fhir(method, path, body=None):
    req = urllib.request.Request(f"{FHIR}/{path}", method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/fhir+json", "Accept": "application/fhir+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode()
        return json.loads(text) if text else {}


def sql(query):
    out = subprocess.run(COMPOSE + ["exec", "-T", "postgres", "psql", "-U", os.environ.get("DATABASE_USERNAME", "spice"),
                                    "-d", "reports_db", "-At", "-F", "|", "-c", query],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def refresh():
    subprocess.run(COMPOSE + ["exec", "-T", "reportsengine", "sh", "/usr/local/bin/refresh-loop.sh", "once"], check=True)


def check(name, actual, expected):
    ok = actual == expected
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {actual!r}, expected {expected!r}"))
    if not ok:
        failures.append(name)


def entry(rtype, urn, resource):
    return {"fullUrl": urn, "resource": {"resourceType": rtype, **resource},
            "request": {"method": "POST", "url": rtype}}


def ident(kind, value):
    return {"system": BASE + kind, "value": value}


def main():
    patients = [("p1", "female", "1980-04-02"), ("p2", "male", "1975-09-15"), ("p3", "female", "1992-01-30")]
    resources = [entry("Organization", "urn:uuid:org", {"name": "Sample Community Clinic", "active": True})]
    for key, gender, born in patients:
        resources.append(entry("Patient", f"urn:uuid:{key}", {"gender": gender, "birthDate": born, "active": True,
                                                              "identifier": [ident("patient-id", key.upper())]}))
    for key, patient, kind in [("e1", "p1", "screening"), ("e2", "p2", "enrollment")]:
        resources.append(entry("Encounter", f"urn:uuid:{key}", {
            "status": "finished", "identifier": [ident("encounter-type", kind)],
            "subject": {"reference": f"urn:uuid:{patient}"}, "serviceProvider": {"reference": "urn:uuid:org"},
            "period": {"start": "2026-11-01T09:00:00Z", "end": "2026-11-01T09:20:00Z"}}))
    for key, enc, patient, code, value in [("o1", "e1", "p1", "Systolic blood pressure", 150),
                                           ("o2", "e1", "p1", "Diastolic blood pressure", 95),
                                           ("o3", "e2", "p2", "Systolic blood pressure", 128),
                                           ("o4", "e2", "p2", "Blood glucose", 7.2)]:
        resources.append(entry("Observation", f"urn:uuid:{key}", {
            "status": "preliminary", "identifier": [ident("observation-type", "vitals")], "code": {"text": code},
            "subject": {"reference": f"urn:uuid:{patient}"}, "encounter": {"reference": f"urn:uuid:{enc}"},
            "effectiveDateTime": "2026-11-01T09:10:00Z", "valueQuantity": {"value": value}}))
    result = fhir("POST", "", {"resourceType": "Bundle", "type": "transaction", "entry": resources})
    ids = {e["response"]["location"].split("/")[0] + str(i): e["response"]["location"].split("/")[1]
           for i, e in enumerate(result["entry"])}
    obs = [ids[k] for k in ids if k.startswith("Observation")]

    refresh()
    check("organization rows", sql("select count(*) from flat.organization_flat"), "1")
    check("patient rows", sql("select count(*) from flat.patient_flat"), "3")
    check("encounter types", sql("select string_agg(encounter_type, ',' order by encounter_type) from flat.encounter_flat"),
          "enrollment,screening")
    check("observation rows", sql("select count(*) from flat.observation_flat"), "4")
    check("observations join encounters", sql(
        "select count(*) from flat.observation_flat o join flat.encounter_flat e on o.encounter_ref = 'Encounter/' || e.id"), "4")

    updated = fhir("GET", f"Observation/{obs[0]}")
    updated["status"] = "amended"
    fhir("PUT", f"Observation/{obs[0]}", updated)
    fhir("DELETE", f"Observation/{obs[1]}")
    refresh()
    check("observation rows after a delete", sql("select count(*) from flat.observation_flat"), "3")
    check("update carried through", sql(f"select status from flat.observation_flat where id = '{obs[0]}'"), "amended")
    check("deleted row is gone", sql(f"select count(*) from flat.observation_flat where id = '{obs[1]}'"), "0")

    if failures:
        sys.exit(f"{len(failures)} check(s) failed: {', '.join(failures)}")
    print("all checks passed")


if __name__ == "__main__":
    main()
