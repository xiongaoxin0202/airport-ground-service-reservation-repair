"""Fetch public ZBTJ weather and airport reference pages. No project rows are sent."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
OUT = HERE / "public_sources"
ASOS = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
CHINA = timezone(timedelta(hours=8))
BLOCKS = ("2025-08-07", "2025-10-06")
PAGES = {
    "airport_profile": "https://www.tbia.cn/mub?m1=307&m2=308",
    "airport_home": "https://www.tbia.cn/",
    "airport_checkin": "https://www.tbia.cn/mub?m1=444&m2=445",
    "airport_airlines": "https://www.tbia.cn/mub?m1=307&m2=312",
    "airport_departures": "https://www.tbia.cn/mub?m1=273&m2=275&m3=432&m4=433",
    "airport_international_departures": "https://www.tbia.cn/mub?m1=273&m2=275&m3=435",
    "airport_arrivals": "https://www.tbia.cn/mub?m1=273&m2=275&m3=432&m4=434",
    "airport_terminal_map": "https://www.tbia.cn/mub?m1=444&m2=456",
    "caac_terminal_2": "https://www.caac.gov.cn/PHONE/XWZX/DFDT/201407/t20140728_19646.html",
    "caac_terminal_1": "https://www.caac.gov.cn/XWZX/HYDT/200804/t20080428_18694.html",
    "caac_stand_safety_standard": "https://www.caac.gov.cn/XXGK/XXGK/BZGF/HYBZ/202411/P020241111523302486219.pdf",
    "aip_reference_mirror": "https://yinlei.org/x-plane10/doc/ZBTJ.pdf",
}


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ignored = 0
        self.text = []
        self.links = []
        self.href = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignored += 1
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = []

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.ignored = max(0, self.ignored - 1)
        if tag == "a" and self.href:
            self.links.append((" ".join(self.label), self.href))
            self.href = None

    def handle_data(self, data):
        value = " ".join(data.split())
        if value and not self.ignored:
            self.text.append(value)
            if self.href:
                self.label.append(value)


def fetch(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=17) as response:
        return response.read(), response.geturl(), response.headers.get_content_type()


def save(path, data):
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def weather_url(block):
    start = date.fromisoformat(block)
    first, last = start - timedelta(days=1), start + timedelta(days=3)
    query = dict(station="ZBTJ", data="metar", year1=first.year, month1=first.month, day1=first.day,
                 year2=last.year, month2=last.month, day2=last.day, tz="Etc/UTC", format="onlycomma")
    return ASOS + "?" + urlencode(query) + "&report_type=3"


def prevailing_visibility(metar):
    for token in metar.split()[2:]:
        if token in {"TEMPO", "BECMG", "NOSIG", "RMK"}:
            break
        if token == "CAVOK":
            return 10000
        if re.fullmatch(r"\d{4}", token):
            return 10000 if token == "9999" else int(token)
    return None


def read_weather(data, block):
    midnight = datetime.fromisoformat(block).replace(tzinfo=CHINA)
    samples = {}
    for item in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        if item["station"] != "ZBTJ" or not item["valid"]:
            continue
        report = item["metar"].strip()
        visibility = prevailing_visibility(report)
        instant = datetime.fromisoformat(item["valid"]).replace(tzinfo=timezone.utc)
        relative = (instant - midnight).total_seconds()
        if visibility is not None and -7200 <= relative < 3 * 86400:
            samples[relative] = dict(time_s=relative, visibility_m=visibility,
                                     valid_utc=instant.isoformat(), metar=report)
    return [samples[key] for key in sorted(samples)]


def main():
    OUT.mkdir(exist_ok=True)
    manifest_path = OUT / "manifest.json"
    weather_path = OUT / "weather_blocks.json"
    manifest = (json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file()
                else {"retrieved_utc": datetime.now(timezone.utc).isoformat(), "references": {}, "weather": {}})
    weather = json.loads(weather_path.read_text(encoding="utf-8")) if weather_path.is_file() else {}
    for block in BLOCKS:
        url = weather_url(block)
        filename = "ZBTJ_METAR_" + block + "_UTC.csv"
        existing = manifest["weather"].get(block, {})
        path = OUT / filename
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == existing.get("sha256"):
            data, resolved, mime = path.read_bytes(), existing["resolved"], existing["mime"]
        else:
            try:
                data, resolved, mime = fetch(url)
            except OSError as failure:
                manifest["weather"][block] = dict(url=url, error=str(failure))
                continue
        content_hash = save(path, data)
        samples = read_weather(data, block)
        if not samples:
            raise RuntimeError("No parsed ZBTJ weather for " + block)
        weather[block] = samples
        manifest["weather"][block] = dict(url=url, resolved=resolved, file=filename, mime=mime, sha256=content_hash,
                                           samples=len(samples), min_visibility_m=min(x["visibility_m"] for x in samples),
                                           sub_1000_m=sum(x["visibility_m"] < 1000 for x in samples))
    weather_path.write_text(json.dumps(weather, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, url in PAGES.items():
        existing = manifest["references"].get(name, {})
        if existing.get("url") == url:
            if existing.get("mime") == "application/pdf" and existing.get("sha256"):
                continue
            if filename := existing.get("file"):
                path = OUT / filename
                if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == existing.get("sha256_text"):
                    continue
        try:
            data, resolved, mime = fetch(url)
            page = PageText()
            if mime != "text/html":
                manifest["references"][name] = dict(url=url, resolved=resolved, mime=mime, sha256=hashlib.sha256(data).hexdigest())
                continue
            page.feed(data.decode("utf-8", errors="replace"))
            filename = name + ".txt"
            lines = "\n".join(page.text)
            links = "\n".join(label + " " + urljoin(resolved, link) for label, link in page.links if label and not link.startswith(("#", "javascript:")))
            digest = save(OUT / filename, (lines + "\n\n" + links + "\n").encode("utf-8"))
            manifest["references"][name] = dict(url=url, resolved=resolved, mime=mime, file=filename,
                                                 sha256_source=hashlib.sha256(data).hexdigest(), sha256_text=digest)
        except OSError as failure:
            manifest["references"][name] = dict(url=url, error=str(failure))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for block, entry in manifest["weather"].items():
        print(block, entry.get("samples"), entry.get("min_visibility_m"), entry.get("sub_1000_m"), entry.get("error", ""))


if __name__ == "__main__":
    main()
