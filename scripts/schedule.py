"""Assign every video a publish time chosen for views and retention, in the audience's zone.

The audience is Indian (the channel is Hindi/Hinglish, the brief rows are Indian channels),
so the schedule is built in IST and counted back from the evening scroll peak:

* Shorts: the post-work, post-dinner mobile peak is 19:00-21:00 IST, with 12:00-14:00 as the
  midday window and weekend late mornings. Upload 1-2 hours *before* the peak, not during it:
  YouTube still has to transcode, index and start testing the video while the rush arrives.
  Thursday, Friday and Saturday are the strongest Shorts days, so they are used first.
* Long-form: 2-3 hours before the same peak (16:00 IST), and Sunday 10:00 IST, which is the
  slot the largest study of long-form uploads found performing best.
* Nothing is published the minute it is finished, and a unit's four Shorts and one long are
  spread over consecutive days instead of dumped together, so each upload gets its own test.
* Consistency beats a perfect slot: the same windows every week, reviewed after four weeks
  against "when your viewers are on YouTube", not after four uploads.

Sources: Buffer (1.8M videos: Friday 16:00/18:00/19:00 strongest for Shorts, 18:00-23:00
overall, Sunday 10:00 for long-form); SocialPilot (301k videos: Friday 16:00-19:00, best days
Friday/Saturday/Thursday, India 18:00/20:00/22:00); WsCube and Dizispark (India: 19:00-23:00
strongest, upload 2-3 h before the peak). Recorded in brand/editing-playbook.md.

    python scripts/schedule.py --episode production/04-something            # assign and write
    python scripts/schedule.py --episode production/04-something --dry-run  # print only
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

try:
    from zoneinfo import ZoneInfo
    IST: tzinfo = ZoneInfo('Asia/Kolkata')
except Exception:  # noqa: BLE001 - zoneinfo needs tzdata; fall back to a fixed offset
    IST = timezone(timedelta(hours=5, minutes=30))

# (hour, minute) in IST, ordered by strength. Shorts first: 17:30 and 18:30 land 1-2 h
# before the 19:00-21:00 peak; 19:30 and 20:30 cover the post-dinner window.
SHORT_SLOTS = [(17, 30), (18, 30), (19, 30), (20, 30)]
# Monday is 0. Thursday, Friday and Saturday first (the strongest Shorts days), then the
# weekdays, Sunday last because its morning window suits long-form better.
SHORT_DAYS = [3, 4, 5, 0, 1, 2, 6]
SHORTS_PER_DAY = 2

# Long-form: two hours before the same evening peak, plus the Sunday morning lean-back slot.
LONG_SLOTS = [((2, 16, 0), 'Wednesday 16:00 IST, two hours before the evening peak'),
              ((4, 16, 0), 'Friday 16:00 IST, the strongest Shorts day and a strong long-form day'),
              ((6, 10, 0), 'Sunday 10:00 IST, the best long-form slot in the largest study')]
LONG_MIN_GAP_DAYS = 3


def _next_day(d: date, weekday: int) -> date:
    return d + timedelta(days=(weekday - d.weekday()) % 7)


def taken_slots(exclude: Path | None = None) -> set[datetime]:
    """Slots already claimed by other episodes' publish.json files, so two units never
    land on the same minute (and two longs never on the same afternoon)."""
    out: set[datetime] = set()
    for mf in sorted(ROOT.glob('production/*/publish.json')):
        if exclude and mf.parent.resolve() == exclude.resolve():
            continue
        try:
            for it in json.loads(mf.read_text(encoding='utf-8')).get('items', []):
                if it.get('publish_at'):
                    out.add(datetime.fromisoformat(it['publish_at']))
        except (ValueError, OSError):
            continue
    return out


def plan(items: list[dict], start: date | None = None, taken: set[datetime] | None = None) -> list[dict]:
    """Return a copy of `items`, each with an ISO `publish_at` in IST."""
    start = start or (datetime.now(IST) + timedelta(days=1)).date()
    taken: set[datetime] = set(taken or ())
    # slots claimed by other episodes also count toward the two-Shorts-a-day cap
    per_day: dict[date, int] = {}
    for dt_ in taken:
        if dt_.time() in {time(h, m) for h, m in SHORT_SLOTS}:
            per_day[dt_.date()] = per_day.get(dt_.date(), 0) + 1
    out, cursor, last_long = [], start, None

    def take(dt: datetime) -> bool:
        if dt in taken:
            return False
        taken.add(dt)
        return True

    shorts = [i for i in items if i.get('kind') != 'long']
    longs = [i for i in items if i.get('kind') == 'long']

    # Long-form first: it anchors the week, and Shorts are placed around it. The minimum
    # gap also applies to longs other episodes have already claimed.
    long_times = {time(hh, mm) for (wd, hh, mm), _ in LONG_SLOTS}
    claimed_longs = [x for x in taken if x.time() in long_times]
    for item in longs:
        placed = None
        for offset in range(0, 60):
            d = cursor + timedelta(days=offset)
            if last_long and (d - last_long).days < LONG_MIN_GAP_DAYS:
                continue
            if any(abs((d - x.date()).days) < LONG_MIN_GAP_DAYS for x in claimed_longs):
                continue
            for (wd, hh, mm), _why in LONG_SLOTS:
                if d.weekday() != wd:
                    continue
                dt = datetime.combine(d, time(hh, mm), IST)
                if dt > datetime.now(IST) and take(dt):
                    placed = dt
                    break
            if placed:
                break
        if not placed:
            raise RuntimeError('could not place a long-form slot in the next 60 days')
        last_long = placed.date()
        out.append(dict(item, publish_at=placed.isoformat(timespec='minutes'),
                        publish_at_utc=placed.astimezone(timezone.utc).isoformat(timespec='minutes'),
                        publish_at_local=placed.strftime('%A %d %B %Y, %H:%M IST')))

    for item in shorts:
        placed = None
        # The first day with a free slot, then: if a strong day (Thu/Fri/Sat) with a free slot
        # falls within the next two days, wait for it; a longer wait costs more than the weaker
        # weekday (owner: publish fast, on schedule).
        def first_free(after: date) -> date | None:
            for k in range(0, 120):
                d = after + timedelta(days=k)
                if per_day.get(d, 0) < SHORTS_PER_DAY and any(
                        take_ok := datetime.combine(d, time(hh, mm), IST) > datetime.now(IST)
                        and datetime.combine(d, time(hh, mm), IST) not in taken for hh, mm in SHORT_SLOTS):
                    return d
            return None
        start_day = first_free(cursor)
        if start_day is None:
            raise RuntimeError('could not place a Short slot in the next 120 days')
        if start_day.weekday() not in SHORT_DAYS[:3]:
            for k in (1, 2):
                d = start_day + timedelta(days=k)
                if d.weekday() in SHORT_DAYS[:3] and first_free(d) == d:
                    start_day = d
                    break
        for offset in range(0, 120):
            d = start_day + timedelta(days=offset)
            if per_day.get(d, 0) >= SHORTS_PER_DAY:
                continue
            for hh, mm in SHORT_SLOTS:
                dt = datetime.combine(d, time(hh, mm), IST)
                if dt <= datetime.now(IST) or not take(dt):
                    continue
                placed = dt
                break
            if placed:
                per_day[d] = per_day.get(d, 0) + 1
                break
        if not placed:
            raise RuntimeError('could not place a Short slot in the next 120 days')
        out.append(dict(item, publish_at=placed.isoformat(timespec='minutes'),
                        publish_at_utc=placed.astimezone(timezone.utc).isoformat(timespec='minutes'),
                        publish_at_local=placed.strftime('%A %d %B %Y, %H:%M IST')))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--episode', required=True)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--start', help='first date to consider, YYYY-MM-DD (default: tomorrow)')
    args = ap.parse_args()
    ep = Path(args.episode)
    manifest = json.loads((ep / 'publish.json').read_text(encoding='utf-8'))
    start = date.fromisoformat(args.start) if args.start else None
    planned = plan(manifest['items'], start, taken_slots(exclude=ep))
    by_key = {i['key']: i for i in planned}
    for item in sorted(planned, key=lambda i: i['publish_at']):
        print(f"  {item['publish_at_local']:38s} {item['key']:10s} {item.get('kind', 'short'):5s} "
              f"{item['title'][:44]}")
    if not args.dry_run:
        manifest['items'] = [by_key[i['key']] for i in manifest['items']]
        manifest['note'] = (manifest.get('note', '') +
                            ' publish_at is in IST (Asia/Kolkata): upload 1-2 h before the '
                            '19:00-21:00 scroll peak, Thursday/Friday/Saturday first.').strip()
        (ep / 'publish.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n',
                                         encoding='utf-8')
        print(f"wrote {ep / 'publish.json'}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
