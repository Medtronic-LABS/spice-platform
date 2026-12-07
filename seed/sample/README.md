# Sample data

Synthetic data to try the application out. Every name is invented.

## 1. Locations

`locations.xlsx` (and the same rows as `locations.csv`): 1 division, 2 districts, 4 upazilas, 8 unions and
24 villages.

Upload it in the web app: **Region**, with the country selected, then upload `locations.xlsx`. The upload accepts
`.xlsx` only, which is why the CSV is there for reading and editing, not for uploading.

Regenerate both files with `python3 generate_locations.py` (the `.xlsx` needs `pip install openpyxl`).

The upload needs the country to exist already, and the only country that is seeded today is Bangladesh (code BD),
so the sheet uses it. A neutral seeded country is part of the seed-data work.

## 2. Facilities and users

`facilities.csv` and `users.csv` describe 3 health facilities with 2 users each. `load_sample_data.py` creates them
through the same API calls the web app makes (create facility, with its users). It skips facilities that already
exist, so it can be run again.

```bash
pip install requests
export SPICE_USERNAME=<an administrator>      # that may create facilities and users: the super user you gave scripts/init-env.sh
export SPICE_PASSWORD=<its password>
export SPICE_SALT=<the web build's password hash key>   # PASSWORD_HASH_KEY in .env
python3 load_sample_data.py                   # SPICE_URL defaults to http://localhost:8080
```

Upload the locations first: the script looks the districts, upazilas and unions up by name.

New users normally get a set-password link by email or SMS. The sample stack sends none, so the script gives the
sample users a password directly (`DEMO_PASSWORD`, default `Spice@2026demo`).

| Username | Role | Facility | Logs in to |
|---|---|---|---|
| `asha.rowan` | CHCP | Riverton North Community Clinic | mobile app |
| `ben.oakley` | NURSE | Riverton North Community Clinic | mobile app |
| `chandra.willow` | HO | Riverton Upazila Health Complex | web |
| `dev.marsh` | NURSE | Riverton Upazila Health Complex | mobile app |
| `esha.linden` | HO | Lakeside General Hospital | web |
| `farid.ashby` | NURSE | Lakeside General Hospital | mobile app |

The roles decide the app: a web login with a CHCP or NURSE user is refused, and the other way round for HO.

These are sample accounts with a published password. Do not use them, or this password, on a real installation.

## 3. Smoke test

`scripts/smoke_test.py check` logs in as the sample users and calls the main APIs (static data, facility and user lists,
and the sync health and failed sync APIs), and exits 1 if any check fails. Run it after the steps above with the same
`SPICE_*` variables. `scripts/smoke_test.py upload` uploads `locations.xlsx`, which the sample loader needs first.

The `Smoke test` GitHub workflow does all of this on a fresh checkout (manual and nightly). It needs a repository secret
`SPICE_REPOS_TOKEN` with read access to the other `spice-*` repositories while they are private.
