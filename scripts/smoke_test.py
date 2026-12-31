#!/usr/bin/env python3
"""Smoke test for a running SPICE stack that has the seed sets and the sample data loaded.

  scripts/smoke_test.py upload   upload seed/sample/locations.xlsx (the sample loader needs the locations first)
  scripts/smoke_test.py check    log in as the sample users and call the main APIs; exit 1 if any check fails
  scripts/smoke_test.py spec DIR save each service's OpenAPI spec into DIR (needs SWAGGER_ENABLED=true and the fhir and sync profiles)

Environment:
  SPICE_URL        gateway address, default http://localhost:8080
  SPICE_USERNAME   the super user given to scripts/init-env.sh
  SPICE_PASSWORD   its password, in plain text
  SPICE_SALT       PASSWORD_HASH_KEY from .env
  DEMO_PASSWORD    password of the sample users, default Spice@2026demo
  SMOKE_SYNC       1 (default) also checks the offline-sync APIs; set 0 for a stack without the sync profile

Needs the requests package. The checks assert on status codes and on a response body that says status=false only,
so they do not depend on the amount of sample data.
"""
import hashlib
import hmac
import json
import os
import sys
from pathlib import Path

import requests

BASE = os.environ.get("SPICE_URL", "http://localhost:8080").rstrip("/")
SAMPLE = Path(__file__).resolve().parent.parent / "seed" / "sample"
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Spice@2026demo")
failures = []
# Published spec name -> (gateway prefix, path of the document in the service).
SPECS = {
    "spice-user-service": ("user-service", "/v3/api-docs"),
    "spice-admin-service": ("admin-service", "/admin/swagger-ui/v3/api-docs"),
    "spice-service": ("spice-service", "/spice/swagger-ui/v3/api-docs"),
    "spice-cql-service": ("cql-service", "/cql/swagger-ui/v3/api-docs"),
    "spice-fhir-mapper": ("fhir-mapper", "/fhir/swagger-ui/v3/api-docs"),
    "spice-notification-service": ("notification-service", "/v3/api-docs"),
    "spice-offline-service": ("offline-service", "/v3/api-docs"),
}


def need(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set")
    return value


class Client:
    """One logged-in user. Web users are identified by a cookie, mobile users by an Authorization header."""

    def __init__(self, username, password, client, salt):
        self.s = requests.Session()
        self.headers = {"Accept": "application/json", "client": client, "TenantId": "0"}
        digest = hmac.new(salt.encode(), password.encode(), hashlib.sha512).hexdigest()
        r = self.s.post(f"{BASE}/auth-service/session", headers=self.headers, timeout=60,
                        files={"username": (None, username), "password": (None, digest)})
        self.status = r.status_code
        self.user = r.json() if r.status_code == 200 else {}
        if r.status_code != 200:
            return
        if r.headers.get("Authorization"):
            self.headers["Authorization"] = r.headers["Authorization"]
        if r.headers.get("TenantId"):
            self.headers["TenantId"] = r.headers["TenantId"]
        cookie = r.headers.get("Set-Cookie", "")
        if "AuthCookie=" in cookie:
            self.s.cookies.clear()
            self.s.cookies.set("AuthCookie", cookie.split("AuthCookie=")[1].split(";")[0])

    def call(self, method, path, **kwargs):
        return self.s.request(method, f"{BASE}{path}", headers=self.headers, timeout=120, **kwargs)


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else ' ' + detail}")
    if not ok:
        failures.append(name)


def expect(name, response, status=200, success_flag=True):
    statuses = status if isinstance(status, tuple) else (status,)
    ok = response.status_code in statuses
    if ok and success_flag and statuses == (200,):
        try:
            body = response.json()
            ok = not (isinstance(body, dict) and body.get("status") is False)
        except ValueError:
            ok = False
    check(name, ok, f"-> HTTP {response.status_code} {response.text[:120]!r}")


def login(username, password, client, salt):
    c = Client(username, password, client, salt)
    check(f"login {username} ({client})", c.status == 200, f"-> HTTP {c.status}")
    return c if c.status == 200 else None


def upload_locations():
    c = login(need("SPICE_USERNAME"), need("SPICE_PASSWORD"), "web", need("SPICE_SALT"))
    if not c:
        sys.exit("admin login failed")
    with open(SAMPLE / "locations.xlsx", "rb") as f:
        r = c.call("POST", "/admin-service/region-details/upload-file", params={"countryId": 1},
                   files={"file": f}, data={"appTypes": "COMMUNITY"})
    if r.status_code != 200:
        sys.exit(f"locations upload failed: HTTP {r.status_code} {r.text[:200]}")
    print("locations uploaded")


def export_specs(out_dir):
    c = login(need("SPICE_USERNAME"), need("SPICE_PASSWORD"), "web", need("SPICE_SALT"))
    if not c:
        sys.exit("admin login failed")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, (prefix, path) in SPECS.items():
        r = c.call("GET", f"/{prefix}{path}")
        try:
            spec = r.json() if r.status_code == 200 else {}
        except ValueError:
            spec = {}
        if not spec.get("paths"):
            sys.exit(f"no spec for {name}: HTTP {r.status_code} {r.text[:200]}")
        # The generated server is the container's own address; readers need their gateway and the service prefix.
        spec["servers"] = [{"url": f"https://{{host}}/{prefix}", "variables": {"host": {"default": "localhost:8080"}}}]
        (out / f"{name}.json").write_text(json.dumps(spec, indent=2))
        print(f"{name}: {len(spec['paths'])} paths")


def run_checks():
    salt = need("SPICE_SALT")
    admin = login(need("SPICE_USERNAME"), need("SPICE_PASSWORD"), "web", salt)
    ho = login("chandra.willow", DEMO_PASSWORD, "web", salt)
    nurse = login("ben.oakley", DEMO_PASSWORD, "mobile", salt)
    chcp = login("asha.rowan", DEMO_PASSWORD, "mobile", salt)

    if nurse:
        expect("static-data user-data (mobile)", nurse.call("POST", "/spice-service/static-data/user-data", json={}))
        expect("static-data form-data (mobile)",
               nurse.call("POST", "/spice-service/static-data/form-data", json={"workflowIds": [1]}))
    if ho:
        # The side menu is a web-only call; the permission row does not include the mobile roles.
        expect("static-data menu (HO, web)", ho.call("POST", "/spice-service/static-data/menu", json={}))
    if admin:
        # list-full is not called by the web or mobile clients; the permission row is SUPER_ADMIN and SHASTIYA_KORMI.
        expect("facility list (admin)", admin.call("POST", "/admin-service/healthfacility/list-full", json={
            "limit": 5, "skip": None, "countryId": 1, "tenantIds": [], "healthFacilityTypes": [], "districtIds": [],
            "chiefdomIds": [], "userBased": False, "searchTerm": "", "includesDisabled": True}))
    if ho:
        expect("user list (HO)", ho.call("POST", "/user-service/user/admin-users", json={
            "countryId": 1, "tenantIds": [], "includesDisabled": True, "roleNames": [], "skip": 0, "limit": 5,
            "searchTerm": "", "userBased": False, "tenantBased": False}))

    if os.environ.get("SMOKE_SYNC", "1") == "1" and admin and chcp:
        sync = "/offline-service/offline-sync"
        expect("failed sync list (admin)", admin.call("GET", f"{sync}/failed"))
        expect("failed sync recovered (admin)", admin.call("GET", f"{sync}/failed/recovered"))
        uid = chcp.user.get("id")
        r = admin.call("GET", f"{sync}/health/users/{uid}")
        expect("sync health of a CHCP (admin)", r)
        if r.status_code == 200:
            check("sync health names the requested user", r.json().get("userId") == uid)
        expect("sync health of an unknown user (admin)", admin.call("GET", f"{sync}/health/users/999999"), 404)
        # The permission filter denies with 401 before the controller's own 403.
        if ho:
            expect("sync health is admin-only (HO)", ho.call("GET", f"{sync}/health/users/{uid}"), (401, 403))
        if nurse:
            expect("sync health is admin-only (mobile)", nurse.call("GET", f"{sync}/health/users/{uid}"), (401, 403))

    print(f"\n{len(failures)} check(s) failed" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "upload":
        upload_locations()
    elif mode == "spec" and len(sys.argv) > 2:
        export_specs(sys.argv[2])
    elif mode == "check":
        sys.exit(run_checks())
    else:
        sys.exit(__doc__)
