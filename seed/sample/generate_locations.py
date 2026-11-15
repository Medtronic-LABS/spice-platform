#!/usr/bin/env python3
"""Writes a small synthetic location hierarchy for the web's region upload.

Outputs next to this script: locations.csv (readable) and locations.xlsx (what the upload accepts: the service
reads .xlsx only). Needs openpyxl for the .xlsx (pip install openpyxl).

The upload requires the country to exist already; the seeded country is "Bangladesh" (code BD), so the sheet
uses it. All other names are invented. Rules checked below come from the admin-service upload:
district code numeric, no leading zero, 4 characters at most; upazila code 3 at most; union code 10 at most;
names limited to letters, digits and . , ' ( ) / - and spaces.
"""
import csv
import re
from pathlib import Path

HEADER = ["country", "country code", "Division", "Division code", "District", "District code",
          "Upazila", "Upazila code", "Union", "Union code", "Village", "Village code"]
COUNTRY, COUNTRY_CODE = "Bangladesh", "BD"
DIVISION, DIVISION_CODE = "Sample Division", "10"
DISTRICTS = {"Riverton": "101", "Lakeside": "102"}
UPAZILAS = {"Riverton": ["Riverton North", "Riverton South"], "Lakeside": ["Lakeside East", "Lakeside West"]}
VILLAGES = ["Oak Hollow", "Willow Bend", "Pine Ridge", "Cedar Grove", "Elm Crossing", "Birch Meadow"]
NAME = re.compile(r"^(?!\s*$)[a-zA-Z0-9 .,'()/-]+$")


def rows():
    union_no = 0
    for district, district_code in DISTRICTS.items():
        for u, upazila in enumerate(UPAZILAS[district], start=1):
            for n in (1, 2):
                union_no += 1
                union, union_code = f"{upazila} Union {n}", f"{district_code}{union_no:02d}"
                for v in range(3):
                    village = VILLAGES[(union_no + v) % len(VILLAGES)]
                    yield [COUNTRY, COUNTRY_CODE, DIVISION, DIVISION_CODE, district, district_code,
                           upazila, f"{u:02d}", union, union_code, village, f"{union_code}{v + 1:02d}"]


def check(data):
    for r in data:
        assert re.fullmatch(r"[1-9]\d{0,3}", r[5]), r
        assert 1 <= len(r[7]) <= 3 and 1 <= len(r[9]) <= 10, r
        assert all(NAME.match(r[i]) for i in (4, 6, 8, 10)), r
    assert len({(r[8], r[10]) for r in data}) == len(data), "duplicate village in a union"


def main():
    out = Path(__file__).parent
    data = list(rows())
    check(data)
    with open(out / "locations.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(data)
    try:
        from openpyxl import Workbook
    except ImportError:
        print("openpyxl not installed: wrote the CSV only")
        return
    wb = Workbook()
    ws = wb.active
    ws.append(HEADER)
    for r in data:
        ws.append(r)  # all values are strings, so codes keep their leading zeros
    wb.save(out / "locations.xlsx")
    print(f"wrote {len(data)} rows to locations.csv and locations.xlsx")


if __name__ == "__main__":
    main()
