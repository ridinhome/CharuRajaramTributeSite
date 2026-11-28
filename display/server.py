#!/usr/bin/env python3
"""Family calendar TV display server.

Reads the shared iCloud calendar (same .env as icloud_calendar.py), caches the
events, and serves a full-screen web page for the TV at http://localhost:8080.

  python3 display/server.py            # live iCloud calendar
  python3 display/server.py --demo     # no iCloud: show data/holidays JSON only
"""
import argparse
import datetime as dt
import json
import os
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from icloud_calendar import ICLOUD_URL, PREFIX, build_ical, load_env  # noqa: E402

STATIC = HERE / "static"
PREFIX_TO_KIND = {v.lower(): v.lower() for v in PREFIX.values()}  # "mas", "ccny", "nyse", "bonds"

state_lock = threading.Lock()
state = {"updated": None, "error": None, "events": []}


def kind_of(title: str) -> str:
    head = title.split(":", 1)[0].strip().lower() if ":" in title else ""
    return PREFIX_TO_KIND.get(head, "family")


def to_local(value, tz: ZoneInfo):
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz)
    return value


def normalize(vevent, tz: ZoneInfo) -> dict | None:
    title = str(vevent.get("summary", "")).strip() or "(no title)"
    if "dtstart" not in vevent:
        return None
    start = to_local(vevent.decoded("dtstart"), tz)
    if "dtend" in vevent:
        end = to_local(vevent.decoded("dtend"), tz)
    elif "duration" in vevent:
        end = start + vevent.decoded("duration")
    else:
        end = start + (dt.timedelta(days=1) if not isinstance(start, dt.datetime) else dt.timedelta(0))
    all_day = not isinstance(start, dt.datetime)
    return {
        "title": title,
        "kind": kind_of(title),
        "allDay": all_day,
        "start": start.isoformat(),
        "end": end.isoformat(),  # all-day: exclusive end date
        "location": str(vevent.get("location", "")).strip(),
    }


def window(tz: ZoneInfo) -> tuple[dt.datetime, dt.datetime]:
    today = dt.datetime.now(tz).date()
    first = today.replace(day=1) - dt.timedelta(days=7)
    last = today + dt.timedelta(days=75)
    return (dt.datetime.combine(first, dt.time(), tz), dt.datetime.combine(last, dt.time(), tz))


def fetch_icloud(tz: ZoneInfo) -> list[dict]:
    import caldav

    name = os.environ.get("CALENDAR_NAME", "Family")
    client = caldav.DAVClient(
        url=os.environ.get("CALDAV_URL", ICLOUD_URL),
        username=os.environ["ICLOUD_USERNAME"],
        password=os.environ["ICLOUD_APP_PASSWORD"],
    )
    names = [n.strip() for n in name.split(",") if n.strip()]
    cals = [c for c in client.principal().calendars() if c.get_display_name() in names]
    if not cals:
        raise RuntimeError(f"Calendar '{name}' not found in iCloud")
    start, end = window(tz)
    out = []
    for cal in cals:
        for obj in cal.search(start=start, end=end, event=True, expand=True):
            for ve in obj.icalendar_instance.walk("VEVENT"):
                ev = normalize(ve, tz)
                if ev:
                    out.append(ev)
    return out


def fetch_demo(tz: ZoneInfo) -> list[dict]:
    from icalendar import Calendar

    data = json.loads((ROOT / "data" / "holidays-2026-2027.json").read_text())["events"]
    stamp = dt.datetime.now(dt.timezone.utc)
    out = []
    for e in data:
        for ve in Calendar.from_ical(build_ical(e, stamp)).walk("VEVENT"):
            out.append(normalize(ve, tz))
    return out


def refresher(fetch, tz: ZoneInfo, minutes: int) -> None:
    while True:
        try:
            events = fetch(tz)
            events.sort(key=lambda e: (e["start"], not e["allDay"], e["title"]))
            with state_lock:
                state.update(events=events, error=None,
                             updated=dt.datetime.now(tz).isoformat(timespec="seconds"))
            print(f"Loaded {len(events)} events", flush=True)
        except Exception as exc:  # keep showing the last good data
            with state_lock:
                state["error"] = str(exc) or exc.__class__.__name__
            print(f"Refresh failed: {exc}", file=sys.stderr, flush=True)
        time.sleep(minutes * 60)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(STATIC), **kw)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/events":
            with state_lock:
                body = json.dumps({**state, "timezone": str(TZ)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *args):  # keep the journal quiet
        pass


TZ = ZoneInfo("America/New_York")


def main() -> int:
    global TZ
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", action="store_true", help="Show the holiday JSON instead of iCloud")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=int(os.environ.get("DISPLAY_PORT", 8080)))
    args = p.parse_args()

    load_env(ROOT / ".env")
    TZ = ZoneInfo(os.environ.get("TIMEZONE", "America/New_York"))
    minutes = int(os.environ.get("REFRESH_MINUTES", 5))

    if not args.demo and not (os.environ.get("ICLOUD_USERNAME") and os.environ.get("ICLOUD_APP_PASSWORD")):
        print("No iCloud credentials in family-calendar/.env, so showing demo data.", file=sys.stderr)
        args.demo = True

    fetch = fetch_demo if args.demo else fetch_icloud
    threading.Thread(target=refresher, args=(fetch, TZ, minutes), daemon=True).start()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Family calendar on http://{args.host}:{args.port}  ({'demo' if args.demo else 'iCloud'})", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
