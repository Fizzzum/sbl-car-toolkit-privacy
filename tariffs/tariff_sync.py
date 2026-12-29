#!/usr/bin/env python3
"""Central ElprisAPI.dk archive. Only completed, fully covered Danish months."""
import datetime as dt
from decimal import Decimal as D
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Copenhagen")
UTC = dt.timezone.utc
HEADER = "SBL_TARIFFS_V1 TREFOR_C DKK_INCL_VAT"
API = "https://data.elprisapi.dk/api/v1/"
FIRST = dt.date(2027, 1, 1)
SLUG = "trefor-el-net"
NAME = "TREFOR El-net"
NATIONAL = {"system_tariff": "systemtarif", "transmission_tariff": "transmissions_nettarif",
            "electricity_tax": "elafgift"}
JANUARY = D("0.4434375"), D("0.01")
VAT = D("1.25")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Source:
    def __init__(self):
        self.last = None

    def __call__(self, path):
        key = os.environ.get("ELPRISAPI_KEY")
        if not key:
            raise ValueError("Missing ELPRISAPI_KEY")
        if self.last is not None:
            time.sleep(max(0, self.last + 5 - time.monotonic()))
        self.last = time.monotonic()
        try:
            request = urllib.request.Request(API + path, headers={"X-Api-Key": key})
            with urllib.request.build_opener(NoRedirect).open(request, timeout=35) as response:
                if response.status != 200:
                    raise ValueError()
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError()
                return json.loads(raw, parse_float=D)
        except urllib.error.HTTPError as error:
            # No retries on 429. Leave the file alone until the next scheduled run.
            raise ValueError(f"ElprisAPI HTTP {error.code}") from None
        except Exception:
            raise ValueError("ElprisAPI transport or JSON error") from None


def next_month(month):
    return month.replace(year=month.year+1, month=1) if month.month == 12 else month.replace(month=month.month+1)


def amount(value, low=0, high=8):
    if type(value) not in (int, D) or not D(value).is_finite() or not low <= value <= high:
        raise ValueError("Missing or implausible DKK/kWh component")
    return D(value)


def periods(fetch):
    owner = fetch("operators/" + SLUG)
    if (owner["slug"], owner["name"], owner["company"]) != (SLUG, NAME, NAME + " A/S"):
        raise ValueError("Unexpected grid owner")
    codes = owner["charge_codes"]
    if len(codes) != 1 or codes[0]["code"] != "C" or dt.date.fromisoformat(codes[0]["valid_from"]) > FIRST:
        raise ValueError("Expected only the consumer C profile")
    data = fetch("tariffs/system")["tariffs"]
    result = {}
    for key, name in NATIONAL.items():
        result[key] = []
        for row in data[name]:
            start = dt.date.fromisoformat(row["valid_from"])
            end = dt.date.fromisoformat(row["valid_to"]) if row["valid_to"] is not None else dt.date.max
            if end <= start:
                raise ValueError("Invalid system tariff interval")
            result[key].append((start, end, amount(row["price_dkk_kwh"])))
    return result


def rates(periods, date):
    result = {}
    for key in NATIONAL:
        matches = [p for start, end, p in periods[key] if start <= date < end]
        if len(matches) != 1:
            raise ValueError(f"Unknown or overlapping {key} on {date}")
        result[key] = matches[0]
    return result


def midnight(day):
    return dt.datetime.combine(day, dt.time(), ZONE).astimezone(UTC)


def monthly(fetch, intervals, month, check_october=False):
    end = next_month(month)
    query = {"start": str(month), "end": str(end-dt.timedelta(days=1)), "unit": "dkk"}
    data = fetch(f"prices/dk1/{SLUG}?" + urllib.parse.urlencode(query))
    if (data["zone"], data["operator"]["slug"], data["operator"]["name"], data["unit"],
            data["start"], data["end"]) != ("dk1", SLUG, NAME, "dkk_per_kwh", query["start"], query["end"]):
        raise ValueError("Wrong area, operator, units or period")
    first = midnight(month)
    hours = (midnight(end)-first) // dt.timedelta(hours=1)
    if not isinstance(data["prices"], list) or len(data["prices"]) != hours:
        raise ValueError(f"Incomplete hourly series for {month}")
    grid = tax = D(0)
    seen = set()
    for row in data["prices"]:
        stamp = dt.datetime.fromisoformat(row["hour"])
        if stamp.tzinfo is None or stamp.minute or stamp.second or stamp.microsecond:
            raise ValueError("Missing offset or non-hourly time")
        utc = stamp.astimezone(UTC)
        if (utc in seen or not first <= utc < midnight(end)
                or stamp.utcoffset() != utc.astimezone(ZONE).utcoffset()):
            raise ValueError("Duplicate, displaced or non-Danish hour")
        seen.add(utc)
        expected = rates(intervals, stamp.date())
        if any(amount(row[k]) != expected[k] for k in NATIONAL):
            raise ValueError("Hourly components disagree with effective national tariffs")
        dso = amount(row["grid_tariff"])
        if dso <= 0:
            raise ValueError("Missing distribution tariff")
        if check_october:
            known = ".0429" if stamp.hour < 6 else ".3863" if 17 <= stamp.hour < 21 else ".1288"
            if dso != D(known) or list(expected.values()) != [D(".072"), D(".043"), D(".008")]:
                raise ValueError("October 2026 disagrees with published rates")
        # Check the API accounting, allowing four-decimal rounding. Discard its spot price.
        subtotal = amount(row["total_excl_vat"], -100, 100)
        if (abs(amount(row["spot_price"], -100, 100)+dso+sum(expected.values())-subtotal) > D(".00025")
                or abs(amount(row["vat"], -25, 25)-subtotal/4) > D(".0001")
                or abs(amount(row["total"], -125, 125)-subtotal*VAT) > D(".00015")):
            raise ValueError("Inconsistent units or VAT")
        grid += dso + expected["system_tariff"] + expected["transmission_tariff"]
        tax += expected["electricity_tax"]
    result = grid*VAT/hours, tax*VAT/hours
    if month == FIRST and result != JANUARY:
        raise ValueError("January 2027 conflicts with verified price sheets")
    return result


def verify(fetch):
    table = periods(fetch)
    for day in range(1, 32):
        if list(rates(table, FIRST.replace(day=day)).values()) != [D(".049"), D(".056"), D(".008")]:
            raise ValueError("January national rates differ from price sheets")
    grid, tax = monthly(fetch, table, dt.date(2026, 10, 1), True)
    print(f"::notice::Verified TREFOR C DK1, October 2026 (745 hours): {grid:.9f} + {tax:.9f} DKK/kWh incl VAT. January 2027 national periods verified.")
    if dt.datetime.now(ZONE).date() >= next_month(FIRST):
        monthly(fetch, table, FIRST)


def update(path, current=None, fetch=None):
    current = (current or dt.datetime.now(ZONE).date()).replace(day=1)
    original = path.read_bytes()
    lines = original.decode("ascii").splitlines()
    if not lines or lines[0] != HEADER or not original.endswith(b"\n"):
        raise ValueError("Invalid archive header or terminator")
    month = FIRST
    for line in lines[1:]:
        key, grid, tax = line.split(",")
        if key != month.strftime("%Y-%m") or month >= current or amount(D(grid), 0, 10) <= 0:
            raise ValueError("Invalid or non-sequential archive")
        amount(D(tax), 0, 10)
        if month == FIRST and (D(grid), D(tax)) != JANUARY:
            raise ValueError("Conflicting archived January")
        month = next_month(month)
    if month >= current:
        return 0
    fetch = fetch or Source()
    table = periods(fetch)
    additions = []
    # Bound catch-up requests. Subsequent daily runs continue with the next missing month.
    while month < current and len(additions) < 3:
        grid, tax = monthly(fetch, table, month)
        additions.append(f"{month:%Y-%m},{grid:.9f},{tax:.9f}\n")
        month = next_month(month)
    output = original + "".join(additions).encode("ascii")
    if len(output) > 65536:
        raise ValueError("Archive exceeds app limit")
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(output)
    tmp.replace(path)
    return len(additions)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "--verify":
            verify(Source())
        else:
            print(f"Added {update(pathlib.Path(sys.argv[1]))} completed month(s)")
    except Exception as error:
        # Never output request headers, response data or tracebacks from the authenticated step.
        message = str(error) if type(error) == ValueError and str(error).startswith("ElprisAPI HTTP ") else type(error).__name__
        print("::error::Tariff validation failed at validation line " + str(__import__("traceback").extract_tb(error.__traceback__)[-1].lineno) + " " + message)
        raise SystemExit(1) from None
