"""Turns the care list into a calendar file the customer downloads and adds to their own calendar.

Nothing is sent anywhere: the file is built in the browser session and only the customer has it.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import care


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def reminders(items: list[care.Item], today: date, horizon_days: int = 365) -> list[tuple[date, care.Item]]:
    out = []
    for i in items:
        if not i.due or i.status not in (care.DUE_NOW, care.DUE_SOON, care.LATER):
            continue
        if (i.due - today).days > horizon_days:
            continue
        when = today + timedelta(days=1) if i.status == care.DUE_NOW else max(today + timedelta(days=1),
                                                                              i.due - timedelta(days=7))
        out.append((when, i))
    return sorted(out, key=lambda x: x[0])


def build(items: list[care.Item], today: date) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Next at home//course prototype//EN", "CALSCALE:GREGORIAN"]
    for n, (when, i) in enumerate(reminders(items, today)):
        checks = care.CHECKLIST.get(i.checklist_key or "", [])
        desc = f"{i.why}\n\nA good job includes:\n" + "\n".join(f"- {c}" for c in checks) if checks else i.why
        desc += "\n\nReminder you set yourself in 'Next at home' (a course prototype). Nothing was booked."
        lines += ["BEGIN:VEVENT", f"UID:next-at-home-{i.key}-{when:%Y%m%d}-{n}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{when:%Y%m%d}", f"DTEND;VALUE=DATE:{when + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_esc(i.title + (' (due now)' if i.status == care.DUE_NOW else ' (due ' + i.due.strftime('%-d %b') + ')'))}",
                  f"DESCRIPTION:{_esc(desc)}", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
