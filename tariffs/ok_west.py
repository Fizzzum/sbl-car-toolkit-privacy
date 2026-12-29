"""Public monthly OK El Højt Forbrug Vest, excluding wind premium and grid."""
import datetime as dt
from decimal import Decimal
from html.parser import HTMLParser
import pathlib
import re
import urllib.request
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Copenhagen")
HEADER = "SBL_OK_HIGH_WEST_V1 DKK_INCL_VAT"
URL = "https://www.ok.dk/privat/produkter/el/priser"


class Visible(HTMLParser):
    hidden = False

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def price(html):
    parser = Visible()
    parser.feed(html)
    text = " ".join(" ".join(parser.parts).split())
    matches = []
    for section in text.split("Sidste måneds gennemsnitspris på ")[1:]:
        if not section.startswith("OK El Højt Forbrug øre/kWh "):
            continue
        west = section.split("Øst for Storebælt")[0].partition("Vest for Storebælt")[2].strip()
        match = re.fullmatch(r"(-?\d{1,4},\d{2}) øre/kWh(?: \1)?", west)
        if not match:
            raise ValueError("Missing or conflicting OK west price")
        matches.append(Decimal(match[1].replace(",", "."))/100)
    if len(matches) != 1:
        raise ValueError("Ambiguous OK monthly table")
    return matches[0]


def fetch():
    with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent":"SBL-Car-Toolkit/1.0 monthly OK price reader"}), timeout=30) as response:
        if response.status != 200 or response.url != URL:
            raise ValueError("Unexpected OK response")
        return price(response.read(5_000_000).decode("utf8"))


def update(path, today, get=fetch):
    original = path.read_bytes()
    lines = original.decode("ascii").splitlines()
    if lines[0] != HEADER or not original.endswith(b"\n"):
        raise ValueError("Unknown format")
    month = (today.replace(day=1)-dt.timedelta(days=1)).strftime("%Y-%m")
    last, previous = lines[-1].split(",")
    if last > month:
        raise ValueError("Unexpected future price")
    if today.day < 5 or last == month:
        return
    value = get()
    if value == Decimal(previous):
        raise ValueError("Possibly stale OK table. Check again tomorrow.")
    path.write_bytes(original+f"{month},{value:.4f}\n".encode("ascii"))


if __name__ == "__main__":
    update(pathlib.Path("ok-west-v1.txt"), dt.datetime.now(ZONE).date())
