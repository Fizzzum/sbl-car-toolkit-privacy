#!/usr/bin/env python3
"""Central DataHub export for SBL Car Toolkit. Public tariff records only.
Rates in DKK/kWh excluding VAT at source; output includes VAT.
Only complete calendar months, Europe/Copenhagen. Append-only archive.
"""
import datetime as dt
import json
import math
import pathlib
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Copenhagen")
UTC = dt.timezone.utc
HEADER = "SBL_TARIFFS_V1 TREFOR_C DKK_INCL_VAT"
API = "https://api.energidataservice.dk/dataset/DatahubPricelist"
FIRST = dt.date(2027, 1, 1)
DSO = "5790000392261"
TSO = "5790000432752"
# Query exact residential tariff, not production/reduced/load tariff or subscriptions.
FILTERS = [
    {"GLN_Number": [DSO], "ChargeType": ["D03"], "ChargeTypeCode": ["C"]},
    {"GLN_Number": [TSO], "ChargeType": ["D03"], "Note": ["Systemtarif", "Nettarif", "Elafgift"]},
]

def get_records(filters):
    url = API + "?" + urllib.parse.urlencode({"filter": json.dumps(filters, separators=(",", ":")), "limit": 10000})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"SBL-Toolkit-tariff-archive"}), timeout=45) as res:
        data = json.loads(res.read(8 * 1024 * 1024 + 1))
    records = data["records"]
    if not isinstance(records, list) or not records or len(records) >= 10000:
        raise ValueError("Missing or potentially truncated source records")
    return records

def local(value):
    stamp = dt.datetime.fromisoformat(value)
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(ZONE).replace(tzinfo=None)
    if stamp.minute or stamp.second or stamp.microsecond:
        raise ValueError("Non-hourly effective boundary; needs review")
    return stamp

def classify(row):
    if row.get("ChargeType") != "D03":
        return None
    if str(row.get("GLN_Number")) == DSO and row.get("ChargeTypeCode") == "C":
        if row.get("ChargeOwner") != "TREFOR El-net A/S":
            raise ValueError("Unexpected grid owner")
        return "dso"
    if str(row.get("GLN_Number")) == TSO:
        return {"Systemtarif":"system", "Nettarif":"transmission", "Elafgift":"tax"}.get(row.get("Note"))
    return None

def prices(row, kind):
    values = [row.get(f"Price{i}") for i in range(1,25)]
    if all(v is None for v in values[1:]) and kind != "dso":
        values = values[:1] * 24
    if any(isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or not 0 <= v <= 8 for v in values):
        raise ValueError("Incomplete or unexpected tariff units")
    return tuple(float(x) for x in values)

def periods(records, first, end):
    grouped = {kind:[] for kind in ("dso","system","transmission","tax")}
    for row in records:
        kind = classify(row)
        if kind is None: continue
        start = local(row["ValidFrom"])
        stop = local(row["ValidTo"]) if row.get("ValidTo") else dt.datetime.max
        if start >= stop: raise ValueError("Invalid tariff interval")
        if stop <= first or start >= end: continue
        grouped[kind].append((start, stop, prices(row, kind)))
    return grouped

def monthly(records, month):
    end_date = next_month(month)
    start = dt.datetime.combine(month, dt.time())
    end = dt.datetime.combine(end_date, dt.time())
    grouped = periods(records, start, end)
    cursor = start.replace(tzinfo=ZONE).astimezone(UTC)
    finish = end.replace(tzinfo=ZONE).astimezone(UTC)
    grid = tax = 0.0
    hours = 0
    while cursor < finish:
        hour = cursor.astimezone(ZONE).replace(tzinfo=None)
        active = {}
        for kind, entries in grouped.items():
            applicable = {rates[hour.hour] for begin, stop, rates in entries if begin <= hour < stop}
            if len(applicable) != 1:
                raise ValueError(f"{month}: missing or ambiguous {kind} tariff at {hour}")
            active[kind] = applicable.pop()
        grid += active["dso"]+active["system"]+active["transmission"]
        tax += active["tax"]
        hours += 1
        cursor += dt.timedelta(hours=1)
    return (grid / hours * 1.25, tax / hours * 1.25)

def next_month(month):
    return month.replace(year=month.year+1,month=1) if month.month==12 else month.replace(month=month.month+1)

def read_archive(path):
    lines = path.read_text().splitlines()
    if not lines or lines[0] != HEADER:
        raise ValueError("Wrong archive header")
    rows = {}
    for line in lines[1:]:
        if not line: continue
        month, grid, tax = line.split(",")
        date = dt.date.fromisoformat(month+"-01")
        if date < FIRST or date in rows or not all(math.isfinite(float(x)) and 0 <= float(x) <= 10 for x in (grid,tax)):
            raise ValueError("Invalid archived rate")
        rows[date] = (grid,tax)
    return rows

def update(path, current=None, fetch=get_records):
    current = current or dt.datetime.now(ZONE).date().replace(day=1)
    existing = read_archive(path)
    missing = []
    m = FIRST
    while m < current:
        if m not in existing: missing.append(m)
        m = next_month(m)
    if not missing: return 0
    records = [row for filters in FILTERS for row in fetch(filters)]
    # Calculate all missing periods before writing. Failure never replaces the existing archive.
    new = {m: tuple(f"{rate:.9f}" for rate in monthly(records,m)) for m in missing}
    values = existing | new
    out = HEADER+"\n"+"".join(f"{m:%Y-%m},{grid},{tax}\n" for m,(grid,tax) in sorted(values.items()))
    if len(out.encode("utf-8")) > 65536: raise ValueError("Archive exceeds app limit")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(out)
    tmp.replace(path)
    return len(new)

if __name__ == "__main__":
    print(f"Added {update(pathlib.Path(sys.argv[1]))} completed month(s)")
