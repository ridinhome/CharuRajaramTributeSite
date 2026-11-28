#!/usr/bin/env python3
"""Create the shared family calendar in iCloud and load the holiday dates into it.

- Creates the calendar (default name "Family") if it doesn't exist yet.
- Adds every date from data/holidays-2026-2027.json as an all-day event.
- Safe to re-run: holiday events have fixed IDs, so they are updated, never
  duplicated. Holidays removed from the data file are removed from the calendar.
- Events your family adds by hand are never touched.

Credentials are read from a .env file next to this script (see .env.example)
or from the environment: ICLOUD_USERNAME and ICLOUD_APP_PASSWORD.
"""
import argparse
import datetime as dt
import json
import os
import sys
import uuid
from pathlib import Path

from icalendar import Calendar, Event

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = HERE / "data" / "holidays-2026-2027.json"
ICLOUD_URL = "https://caldav.icloud.com/"
UID_SUFFIX = "@family-calendar-holidays"
UID_NAMESPACE = uuid.UUID("6f1c2a52-8a51-4d1e-9a8e-2b8f0f6a7c11")

PREFIX = {
    "mamaroneck-ave-school": "MAS",
    "cuny-ccny": "CCNY",
    "nyse": "NYSE",
    "sifma": "Bonds",
}
SOURCE_NAME = {
    "mamaroneck-ave-school": "Mamaroneck UFSD – Mamaroneck Avenue School",
    "cuny-ccny": "City College of New York (CUNY)",
    "nyse": "New York Stock Exchange",
    "sifma": "SIFMA (US bond market)",
}


def load_env(path: Path) -> None:
    """Load KEY=VALUE lines from a .env file without overriding real env vars."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def event_uid(ev: dict) -> str:
    key = f"{ev['calendar']}|{ev['start']}|{ev['type']}"
    return f"{uuid.uuid5(UID_NAMESPACE, key)}{UID_SUFFIX}"


def build_ical(ev: dict, stamp: dt.datetime) -> str:
    start = dt.date.fromisoformat(ev["start"])
    last = dt.date.fromisoformat(ev.get("end", ev["start"]))
    title = f"{PREFIX.get(ev['calendar'], ev['calendar'])}: {ev['title']}"
    if ev.get("status") == "verify":
        title += " (tentative)"

    notes = [f"Source: {SOURCE_NAME.get(ev['calendar'], ev['calendar'])}"]
    if ev.get("note"):
        notes.append(ev["note"])
    if ev.get("status") == "verify":
        notes.append("Not yet confirmed against the official calendar.")

    e = Event()
    e.add("uid", event_uid(ev))
    e.add("dtstamp", stamp)
    e.add("summary", title)
    e.add("dtstart", start)
    e.add("dtend", last + dt.timedelta(days=1))  # all-day DTEND is exclusive
    e.add("transp", "TRANSPARENT")  # show as "free" so it doesn't block invites
    e.add("categories", [PREFIX.get(ev["calendar"], ev["calendar"])])
    e.add("description", "\n".join(notes))

    cal = Calendar()
    cal.add("prodid", "-//Family Calendar//Holiday Loader//EN")
    cal.add("version", "2.0")
    cal.add_component(e)
    return cal.to_ical().decode()


def load_events(path: Path, skip_tentative: bool, sources: set | None) -> list[dict]:
    events = json.loads(path.read_text())["events"]
    if skip_tentative:
        events = [e for e in events if e.get("status") != "verify"]
    if sources:
        events = [e for e in events if e["calendar"] in sources]
    return events


def write_ics(events: list[dict], out: Path, name: str) -> None:
    stamp = dt.datetime.now(dt.timezone.utc)
    cal = Calendar()
    cal.add("prodid", "-//Family Calendar//Holiday Loader//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", name)
    for ev in events:
        for comp in Calendar.from_ical(build_ical(ev, stamp)).walk("VEVENT"):
            cal.add_component(comp)
    out.write_bytes(cal.to_ical())
    print(f"Wrote {len(events)} events to {out}")


def sync(events: list[dict], url: str, user: str, password: str, name: str,
         dry_run: bool) -> None:
    import caldav

    client = caldav.DAVClient(url=url, username=user, password=password)
    principal = client.principal()

    calendar = next((c for c in principal.calendars() if c.get_display_name() == name), None)
    if calendar is None:
        if dry_run:
            print(f"[dry run] Would create calendar '{name}' and add {len(events)} events.")
            return
        calendar = principal.make_calendar(name=name, supported_calendar_component_set=["VEVENT"])
        print(f"Created calendar '{name}'.")
    else:
        print(f"Found existing calendar '{name}'.")

    wanted = {event_uid(ev): ev for ev in events}
    existing = {}
    for obj in calendar.events():
        comp = obj.icalendar_component
        uid = str(comp.get("uid", ""))
        if uid.endswith(UID_SUFFIX):
            existing[uid] = obj

    stamp = dt.datetime.now(dt.timezone.utc)
    added = updated = removed = 0
    for uid, ev in wanted.items():
        if dry_run:
            continue
        ical = build_ical(ev, stamp)
        if uid in existing:
            existing[uid].data = ical
            existing[uid].save()
            updated += 1
        else:
            calendar.save_event(ical)
            added += 1

    for uid, obj in existing.items():
        if uid not in wanted:
            if not dry_run:
                obj.delete()
            removed += 1

    prefix = "[dry run] " if dry_run else ""
    if dry_run:
        print(f"{prefix}Would add {len(wanted.keys() - existing.keys())}, "
              f"update {len(wanted.keys() & existing.keys())}, remove {removed} holiday events.")
    else:
        print(f"Added {added}, updated {updated}, removed {removed} holiday events.")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default=None, help="Calendar name (default: Family, or CALENDAR_NAME)")
    p.add_argument("--data", type=Path, default=DEFAULT_DATA, help="Holiday JSON file")
    p.add_argument("--skip-tentative", action="store_true", help="Leave out dates not yet confirmed")
    p.add_argument("--only", nargs="+", choices=sorted(PREFIX), help="Only load these sources")
    p.add_argument("--dry-run", action="store_true", help="Show what would change, change nothing")
    p.add_argument("--ics", type=Path, help="Write an .ics file instead of syncing to iCloud")
    p.add_argument("--url", default=None, help=argparse.SUPPRESS)  # for testing against another CalDAV server
    args = p.parse_args()

    load_env(HERE / ".env")
    name = args.name or os.environ.get("CALENDAR_NAME", "Family")
    events = load_events(args.data, args.skip_tentative, set(args.only) if args.only else None)

    if args.ics:
        write_ics(events, args.ics, name)
        return 0

    user = os.environ.get("ICLOUD_USERNAME")
    password = os.environ.get("ICLOUD_APP_PASSWORD")
    if not user or not password:
        print("Set ICLOUD_USERNAME and ICLOUD_APP_PASSWORD in family-calendar/.env "
              "(copy .env.example). Use an app-specific password from appleid.apple.com.",
              file=sys.stderr)
        return 1

    try:
        sync(events, args.url or os.environ.get("CALDAV_URL", ICLOUD_URL), user, password, name, args.dry_run)
    except Exception as exc:  # caldav raises a variety of error types
        msg = str(exc)
        if "401" in msg or "Unauthorized" in msg:
            print("iCloud rejected the sign-in. Check ICLOUD_USERNAME and that "
                  "ICLOUD_APP_PASSWORD is an app-specific password.", file=sys.stderr)
        else:
            print(f"Sync failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
