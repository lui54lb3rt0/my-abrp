#!/usr/bin/env python3
"""Download every EV charging station in Portugal from OpenStreetMap (Overpass)
and write a compact chargers.json for the planner.

Each item: [lat, lng, name, operator, max_kW or null, has_CCS (0/1)]
Run by .github/workflows/chargers.yml; can also be run by hand.
"""
import datetime, json, os, re, sys, time, urllib.parse, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "chargers.json")
SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
QUERY = """[out:json][timeout:300];
area["ISO3166-1"="PT"][admin_level=2]->.pt;
nwr["amenity"="charging_station"](area.pt);
out center tags;"""


def fetch():
    body = urllib.parse.urlencode({"data": QUERY}).encode()
    errors = []
    for attempt in range(2):
        for url in SERVERS:
            try:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": "my-abrp charger updater (github.com/lui54lb3rt0/my-abrp)"})
                with urllib.request.urlopen(req, timeout=400) as r:
                    data = json.loads(r.read().decode("utf-8"))
                if data.get("elements"):
                    print(f"{url}: {len(data['elements'])} elements")
                    return data["elements"]
                errors.append(f"{url}: {data.get('remark', 'no elements')}")
            except Exception as e:  # noqa: BLE001
                errors.append(f"{url}: {e}")
        time.sleep(60)
    sys.exit("All Overpass servers failed:\n" + "\n".join(errors))


NUM = re.compile(r"([\d.]+)\s*(kw|w)?", re.I)


def power(tags):
    dc = anyp = 0.0
    ccs = False
    for k, v in tags.items():
        if re.match(r"^socket:(type2_combo|ccs)", k):
            ccs = True
        if not re.search(r"output|maxpower", k):
            continue
        for m in NUM.finditer(str(v)):
            try:
                val = float(m.group(1))
            except ValueError:
                continue
            if (m.group(2) or "").lower() == "w" and val > 1000:
                val /= 1000
            anyp = max(anyp, val)
            if re.search(r"type2_combo|ccs", k):
                dc = max(dc, val)
    kw = dc or anyp or None
    return (round(kw, 1) if kw else None), int(ccs or dc > 0)


def main():
    items = []
    for el in fetch():
        t = el.get("tags", {})
        lat = el.get("lat", el.get("center", {}).get("lat"))
        lng = el.get("lon", el.get("center", {}).get("lon"))
        if lat is None or lng is None:
            continue
        kw, ccs = power(t)
        name = t.get("name") or t.get("brand") or t.get("operator") or "Charger"
        op = t.get("operator") or t.get("network") or t.get("brand") or ""
        items.append([round(lat, 6), round(lng, 6), name, op, kw, ccs])
    items.sort()
    old = None
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    if old and old.get("items") == items:
        print("No changes")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.date.today().isoformat(), "items": items}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {len(items)} chargers")


if __name__ == "__main__":
    main()
