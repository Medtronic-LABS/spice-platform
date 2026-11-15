#!/usr/bin/env python3
"""Creates the sample health facilities and users through the same API calls the web app makes.

Run it after the locations are uploaded (see README.md). It is safe to run again: facilities that already exist
are skipped.

Environment:
  SPICE_URL        gateway address, default http://localhost:8080
  SPICE_USERNAME   an administrator that may create facilities and users
  SPICE_PASSWORD   its password, in plain text
  SPICE_SALT       the password-hashing salt the web build uses (REACT_APP_PASSWORD_HASH_KEY)
  DEMO_PASSWORD    password to give the sample users, default Spice@2026demo
  SPICE_COUNTRY_ID country id, default 1
  SPICE_CULTURE_ID language of the sample users, default 1 (English)

Needs the requests package (pip install requests).
"""
import csv
import hashlib
import hmac
import os
import sys
from pathlib import Path

import requests

HERE = Path(__file__).parent
BASE = os.environ.get("SPICE_URL", "http://localhost:8080").rstrip("/")
COUNTRY_ID = int(os.environ.get("SPICE_COUNTRY_ID", "1"))
CULTURE_ID = int(os.environ.get("SPICE_CULTURE_ID", "1"))  # 1 = English in the seeded data
APP_TYPES = ["COMMUNITY"]


def hmac_hash(password: str, salt: str) -> str:
    return hmac.new(salt.encode(), password.encode(), hashlib.sha512).hexdigest()


class Api:
    def __init__(self):
        self.s = requests.Session()
        self.headers = {"Accept": "application/json", "client": "web", "TenantId": "0"}

    def login(self, username, password, salt):
        r = self.s.post(f"{BASE}/auth-service/session", headers=self.headers, timeout=60,
                        files={"username": (None, username), "password": (None, hmac_hash(password, salt))})
        r.raise_for_status()
        if r.headers.get("Authorization"):
            self.headers["Authorization"] = r.headers["Authorization"]
        if r.headers.get("TenantId"):
            self.headers["TenantId"] = r.headers["TenantId"]
        elif isinstance(r.json(), dict) and r.json().get("tenantId") is not None:
            self.headers["TenantId"] = str(r.json()["tenantId"])
        cookie = r.headers.get("Set-Cookie", "")
        if "AuthCookie=" in cookie:
            self.s.cookies.clear()
            self.s.cookies.set("AuthCookie", cookie.split("AuthCookie=")[1].split(";")[0])

    def call(self, method, path, payload=None, params=None):
        r = self.s.request(method, f"{BASE}{path}", headers=self.headers, json=payload, params=params, timeout=120)
        try:
            body = r.json()
        except ValueError:
            body = {"raw": r.text}
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {str(body)[:300]}")
        return body


def entities(body):
    for key in ("entityList", "entity", "data"):
        if isinstance(body.get(key), list):
            return [x for x in body[key] if isinstance(x, dict)]
    return []


def read_csv(name):
    with open(HERE / name, newline="") as f:
        return list(csv.DictReader(f))


def set_demo_passwords(api, facility_name, usernames, demo_hash):
    """New users normally get a set-password link by email or SMS; the sample stack has no mail, so set one
    directly, and give them a language."""
    facilities = entities(api.call("POST", "/admin-service/healthfacility/list-full", {
        "limit": 50, "skip": None, "countryId": COUNTRY_ID, "tenantIds": [], "healthFacilityTypes": [],
        "districtIds": [], "chiefdomIds": [], "userBased": False, "searchTerm": facility_name,
        "includesDisabled": True}))
    tenant = next(f["tenantId"] for f in facilities if f["name"] == facility_name)
    users = entities(api.call("POST", "/user-service/user/admin-users", {
        "countryId": COUNTRY_ID, "tenantIds": [tenant], "includesDisabled": True, "roleNames": [], "skip": 0,
        "limit": 50, "searchTerm": "", "userBased": False, "tenantBased": True, "isSiteUsers": None, "isFacilityUsersOnly": True}))
    for user in users:
        if user.get("username") in usernames:
            api.call("POST", "/user-service/user/change-user-password",
                     {"userId": user["id"], "newPassword": demo_hash})
            # Without a culture the mobile app's data download fails (spice-service reads it from the user).
            api.call("POST", "/user-service/user/update-culture", {"id": user["id"], "culture": {"id": CULTURE_ID}})


def main():
    try:
        username, password, salt = (os.environ["SPICE_USERNAME"], os.environ["SPICE_PASSWORD"],
                                    os.environ["SPICE_SALT"])
    except KeyError as missing:
        sys.exit(f"Set {missing.args[0]} (see the top of this file)")
    demo_password = os.environ.get("DEMO_PASSWORD", "Spice@2026demo")

    api = Api()
    api.login(username, password, salt)
    tenant = api.headers["TenantId"]
    print(f"logged in as {username} (tenant {tenant})")

    districts = entities(api.call("POST", "/admin-service/district/district-list", {
        "countryId": COUNTRY_ID, "appTypes": APP_TYPES, "tenantId": tenant, "is_active": True, "searchTerm": ""}))
    workflows = [w["id"] for w in entities(api.call("POST", "/admin-service/clinical-workflow/list",
                                                    {"countryId": COUNTRY_ID})) if w.get("readOnly") is not True]
    role_groups = api.call("POST", "/user-service/user/roles-list", {"countryId": COUNTRY_ID}).get("entity", {})
    roles = {r["name"]: r["id"] for group in role_groups.values() for r in group}
    timezones = api.call("GET", "/spice-service/timezone")
    timezones = timezones if isinstance(timezones, list) else entities(timezones)
    timezone = next((t for t in timezones if "bangladesh" in str(t.get("description", "")).lower()), timezones[0])

    users_by_facility = {}
    for u in read_csv("users.csv"):
        users_by_facility.setdefault(u["facility"], []).append(u)

    created = []
    for f in read_csv("facilities.csv"):
        name = f["name"]
        if not api.call("GET", "/user-service/organization/check-facility-name-unique", params={"name": name}).get("unique", True):
            print(f"skip {name} (exists)")
            continue
        district = next((d for d in districts if d["name"] == f["district"]), None)
        if not district:
            sys.exit(f"district {f['district']} not found: upload the locations first")
        chiefdoms = entities(api.call("POST", "/admin-service/chiefdom/all", {
            "tenantId": district["tenantId"], "isPaginated": False, "searchTerm": ""}))
        chiefdom = next((c for c in chiefdoms if c["name"] == f["upazila"]), None)
        if not chiefdom:
            sys.exit(f"upazila {f['upazila']} not found in {f['district']}: upload the locations first")
        wanted = {n.strip() for n in f["unions"].split(";") if n.strip()}
        villages = entities(api.call("POST", "/admin-service/villages-list", {
            "countryId": COUNTRY_ID, "districtId": district["id"], "chiefdomId": chiefdom["id"],
            "appTypes": APP_TYPES}))
        village_ids = [v["id"] for v in villages if v.get("name") in wanted]
        users = [{
            "appTypes": APP_TYPES, "firstName": u["first_name"], "lastName": u["last_name"], "gender": u["gender"],
            "username": u["username"], "phoneNumber": u["phone_number"], "country": {"id": COUNTRY_ID},
            "roleIds": [roles[u["role"]]], "timezone": {"id": timezone["id"]},
        } for u in users_by_facility.get(name, [])]
        payload = {
            "appTypes": APP_TYPES, "name": name, "type": f["type"], "address": f["address"],
            "district": district, "chiefdom": chiefdom, "cityName": f["upazila"], "latitude": f["latitude"],
            "longitude": f["longitude"], "postalCode": f["postal_code"], "country": {"id": COUNTRY_ID},
            "language": "English", "parentTenantId": chiefdom["tenantId"], "linkedSupervisorIds": [],
            "linkedVillageIds": village_ids, "customizedWorkflowIds": [], "clinicalWorkflowIds": workflows,
            "users": users,
        }
        body = api.call("POST", "/user-service/organization/create-healthfacility", payload)
        print(f"created {name}: {str(body.get('message', body))[:120]}")
        set_demo_passwords(api, name, {u["username"] for u in users_by_facility.get(name, [])},
                           hmac_hash(demo_password, salt))
        created.append(name)
    print(f"done: {len(created)} facilities created")


if __name__ == "__main__":
    main()
