"use strict";
const REFRESH_MS = 5 * 60 * 1000;   // fetch events from the Pi's server
const UPCOMING_DAYS = 21;
let data = { events: [], timezone: undefined, updated: null, error: null };

const pad = (n) => String(n).padStart(2, "0");
const keyOfUTC = (d) => `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
const utcFromKey = (k) => { const [y, m, d] = k.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); };
const addDays = (k, n) => { const d = utcFromKey(k); d.setUTCDate(d.getUTCDate() + n); return keyOfUTC(d); };

function tzKey(date) {  // YYYY-MM-DD of a moment in the calendar's time zone
  return new Intl.DateTimeFormat("en-CA", { timeZone: data.timezone, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(date);
}
function timeLabel(date) {
  return new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, hour: "numeric", minute: "2-digit" })
    .format(date).replace(":00", "").replace(" ", "").toLowerCase();
}
const dayLabel = (k, opts) => utcFromKey(k).toLocaleDateString("en-US", { timeZone: "UTC", ...opts });

// Map "YYYY-MM-DD" -> events that touch that day.
function indexByDay(events) {
  const map = new Map();
  const put = (k, e) => { if (!map.has(k)) map.set(k, []); map.get(k).push(e); };
  for (const e of events) {
    let first, endExcl;
    if (e.allDay) { first = e.start.slice(0, 10); endExcl = e.end.slice(0, 10); }
    else {
      const s = new Date(e.start), en = new Date(e.end);
      first = tzKey(s);
      endExcl = en > s ? addDays(tzKey(new Date(en - 1)), 1) : addDays(first, 1);
    }
    if (endExcl <= first) endExcl = addDays(first, 1);
    for (let k = first, i = 0; k < endExcl && i < 60; k = addDays(k, 1), i++) put(k, e);
  }
  for (const list of map.values()) list.sort((a, b) => (b.allDay - a.allDay) || a.start.localeCompare(b.start));
  return map;
}

// Color already shows the source, so drop the "MAS: " style prefix on screen.
const shown = (e) => (e.kind === "family" ? e.title : e.title.replace(/^[^:]+:\s*/, ""));

function chip(e) {
  const el = document.createElement("div");
  el.className = `chip k-${e.kind}`;
  if (!e.allDay) {
    const t = document.createElement("span"); t.className = "t"; t.textContent = timeLabel(new Date(e.start));
    el.append(t);
  }
  el.append(shown(e));
  return el;
}

function agendaItem(e, k, showDay) {
  const li = document.createElement("li");
  li.className = `k-${e.kind}`;
  const div = document.createElement("div");
  const when = document.createElement("span"); when.className = "when";
  const parts = [];
  if (showDay) parts.push(dayLabel(k, { weekday: "short", month: "short", day: "numeric" }));
  if (e.allDay) {
    const last = addDays(e.end.slice(0, 10), -1);
    if (last !== e.start.slice(0, 10)) parts.push(`until ${dayLabel(last, { month: "short", day: "numeric" })}`);
    else if (!showDay) parts.push("All day");
  } else {
    parts.push(`${timeLabel(new Date(e.start))}–${timeLabel(new Date(e.end))}`);
  }
  when.textContent = parts.join(" · ");
  div.append(when, shown(e) + (e.location ? ` · ${e.location}` : ""));
  li.append(div);
  return li;
}

function empty(text) { const li = document.createElement("li"); li.className = "empty"; li.textContent = text; return li; }

function render() {
  const now = new Date();
  const today = tzKey(now);
  const byDay = indexByDay(data.events);

  // Clock
  document.getElementById("time").textContent =
    new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, hour: "numeric", minute: "2-digit" }).format(now);
  document.getElementById("date").textContent = dayLabel(today, { weekday: "long", month: "long", day: "numeric", year: "numeric" });

  // Month grid: whole weeks covering this month
  const first = today.slice(0, 8) + "01";
  document.getElementById("month-title").textContent = dayLabel(first, { month: "long", year: "numeric" });
  const start = addDays(first, -utcFromKey(first).getUTCDay());
  const nextMonth = keyOfUTC(new Date(Date.UTC(+first.slice(0, 4), +first.slice(5, 7), 1)));
  const weeks = Math.ceil((utcFromKey(nextMonth) - utcFromKey(start)) / 864e5 / 7);
  const grid = document.getElementById("grid");
  grid.style.gridTemplateRows = `repeat(${weeks}, 1fr)`;
  grid.replaceChildren();
  const maxChips = weeks > 5 ? 3 : 4;
  for (let i = 0; i < weeks * 7; i++) {
    const k = addDays(start, i);
    const cell = document.createElement("div");
    const dow = utcFromKey(k).getUTCDay();
    cell.className = "cell" + (k.slice(0, 7) !== first.slice(0, 7) ? " other" : "") +
      (k === today ? " today" : "") + (dow === 0 || dow === 6 ? " weekend" : "");
    const num = document.createElement("div"); num.className = "num"; num.textContent = +k.slice(8);
    cell.append(num);
    const list = byDay.get(k) || [];
    list.slice(0, maxChips).forEach((e) => cell.append(chip(e)));
    if (list.length > maxChips) {
      const m = document.createElement("div"); m.className = "more"; m.textContent = `+${list.length - maxChips} more`;
      cell.append(m);
    }
    grid.append(cell);
  }

  // Today + upcoming
  const todayList = document.getElementById("today");
  const todays = (byDay.get(today) || []).filter((e) => e.allDay || new Date(e.end) > now);
  todayList.replaceChildren(...(todays.length ? todays.map((e) => agendaItem(e, today, false)) : [empty("Nothing scheduled")]));

  const up = document.getElementById("upcoming");
  up.replaceChildren();
  const seen = new Set(todays);
  for (let i = 1; i <= UPCOMING_DAYS; i++) {
    const k = addDays(today, i);
    for (const e of byDay.get(k) || []) {
      if (seen.has(e)) continue;  // multi-day events listed once
      seen.add(e);
      up.append(agendaItem(e, k, true));
    }
  }
  if (!up.children.length) up.append(empty("Nothing in the next 3 weeks"));
  // Drop items that don't fit on screen
  while (up.lastChild && up.scrollHeight > up.clientHeight) up.lastChild.remove();

  const status = document.getElementById("status");
  const upd = data.updated ? new Date(data.updated).toLocaleTimeString("en-US", { timeZone: data.timezone, hour: "numeric", minute: "2-digit" }) : "—";
  status.textContent = data.error ? `Can't reach iCloud (${data.error}). Showing data from ${upd}.` : `Updated ${upd}`;
  status.classList.toggle("err", !!data.error);
}

async function load() {
  try {
    const r = await fetch("/api/events", { cache: "no-store" });
    if (r.ok) data = await r.json();
  } catch (_) { /* server restarting; keep old data */ }
  render();
}

load();
setInterval(load, REFRESH_MS);
setInterval(render, 30 * 1000);                          // clock + day rollover
setTimeout(() => location.reload(), 6 * 3600 * 1000);   // fresh page every 6 h
