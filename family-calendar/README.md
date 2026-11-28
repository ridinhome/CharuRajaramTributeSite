# Family Calendar

One shared iCloud calendar for the family, pre-loaded with:

| Prefix | Source |
|---|---|
| `MAS:` | Mamaroneck UFSD – Mamaroneck Avenue School |
| `CCNY:` | City College of New York (CUNY) |
| `NYSE:` | New York Stock Exchange closures / early closes |
| `Bonds:` | SIFMA US bond-market closures / early closes |

Dates still being confirmed are labeled **(tentative)**. See `RESEARCH.md` for sources.

## 1. One-time setup (on the Raspberry Pi or any computer with Python 3)

```bash
cd family-calendar
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env        # fill in your Apple ID and app-specific password
```

**App-specific password:** sign in at https://account.apple.com → *Sign-In and Security* →
*App-Specific Passwords* → **+**, name it "Family Calendar". Use that password, not
your normal Apple ID password. You can revoke it there at any time.

## 2. Create the calendar in iCloud and load the holidays

```bash
python3 icloud_calendar.py --dry-run     # preview, changes nothing
python3 icloud_calendar.py               # create "Family" calendar + add holidays
```

Options:
- `--skip-tentative`: leave out unconfirmed dates
- `--only …`: load only some sources, e.g. `--only mamaroneck-ave-school cuny-ccny`
- `--name "Rajaram Family"`: use a different calendar name
- `--ics family.ics`: write a file instead of using iCloud (import it by hand in Calendar)

Re-running is safe: holiday events are updated in place, never duplicated. When
`data/holidays-2026-2027.json` changes (e.g. a tentative date is confirmed), run it
again. **Events your family adds by hand are never changed or deleted.**

## 3. Share it with the family (done in Apple's Calendar app)

Apple doesn't let scripts manage sharing, so this step is manual:

- **iPhone/iPad:** Calendar → *Calendars* → ⓘ next to "Family" → *Add Person* → enter
  each family member's Apple ID email. They accept the invite and can add events.
- **Mac:** Calendar → right-click "Family" → *Share Calendar…* → add people.

Make sure each person has **View & Edit** so they can add events.

## 4. Adding events going forward

Anyone with access just creates events in the "Family" calendar on their iPhone,
iPad or Mac, or picks "Family" as the calendar when accepting an invite.
