"""Packaging, scheduling and scheduled upload: the rules in brand/editing-playbook.md,
checked in code so that every video gets the same treatment."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import packaging  # noqa: E402
import publish_youtube as PY  # noqa: E402
import schedule  # noqa: E402


# ------------------------------------------------------------------ titles
def test_good_title_passes():
    assert packaging.check_title('Voyager 1 Ne Bolna Kyun Band Kar Diya?', 'Voyager 1') == []


def test_title_too_long_is_flagged():
    problems = packaging.check_title('Voyager 1 ' + 'bahut ' * 20 + 'door hai', 'Voyager 1')
    assert any('the limit is 100' in p for p in problems)
    assert any('keep it under 60' in p for p in problems)


def test_keyword_must_be_in_front():
    problems = packaging.check_title('Ek spacecraft ne bolna band kar diya, Voyager 1', 'Voyager 1')
    assert any('first 40 characters' in p for p in problems)


def test_all_caps_hurts_education():
    problems = packaging.check_title('Voyager 1 CHUP HAI: NASA KA SACH', 'Voyager 1')
    assert any('ALL CAPS' in p for p in problems)


def test_clickbait_is_refused():
    problems = packaging.check_title('Voyager 1 ka shocking sach', 'Voyager 1')
    assert any('clickbait' in p for p in problems)


def test_build_title_prefers_the_keyword_first():
    t = packaging.build_title('Voyager 1', 'bolna kyun band kar diya')
    assert t.startswith('Voyager 1') and len(t) <= packaging.TITLE_HARD


# ------------------------------------------------------------------ descriptions
def _desc(first='Voyager 1 ka signal 18 November 2026 se khaali hai.', tags='#Voyager1 #NASA #SpaceMystery'):
    return first + '\n\nDISCLOSURE\nAI voice.\n\n' + tags


def test_good_description_passes():
    assert packaging.check_description(_desc(), 'Voyager 1') == []


def test_description_names_subject_in_first_line():
    problems = packaging.check_description(_desc(first='Ek spacecraft chup ho gaya.'), 'Voyager 1')
    assert any('first line' in p for p in problems)


def test_too_many_hashtags():
    problems = packaging.check_description(_desc(tags='#a #b #c #d #e #f #g'), 'Voyager 1')
    assert any('hashtags' in p for p in problems)


def test_generic_hashtags():
    problems = packaging.check_description(_desc(tags='#Voyager1 #viral #fyp'), 'Voyager 1')
    assert any('generic hashtags' in p for p in problems)


def test_no_angle_brackets():
    problems = packaging.check_description(_desc() + ' <script>', 'Voyager 1')
    assert any('< or >' in p for p in problems)


# ------------------------------------------------------------------ scheduling
ITEMS = ([{'key': f'short-0{i}', 'kind': 'short', 'title': f'S{i}'} for i in range(1, 5)]
         + [{'key': 'long', 'kind': 'long', 'title': 'L'}])


def test_every_item_gets_a_future_ist_slot():
    planned = schedule.plan(ITEMS, start=date(2026, 12, 7))
    assert len(planned) == 5
    for it in planned:
        dt = datetime.fromisoformat(it['publish_at'])
        assert dt.tzinfo is not None and dt.utcoffset() == timedelta(hours=5, minutes=30)
        assert dt > datetime.now(schedule.IST)


def test_shorts_are_not_dumped_on_one_day():
    planned = schedule.plan(ITEMS, start=date(2026, 12, 7))
    days = [datetime.fromisoformat(i['publish_at']).date() for i in planned if i['kind'] == 'short']
    assert len(set(days)) >= 2, days


def test_short_slots_are_before_or_inside_the_evening_peak():
    planned = schedule.plan(ITEMS, start=date(2026, 12, 7))
    for it in planned:
        if it['kind'] == 'short':
            hh = datetime.fromisoformat(it['publish_at']).hour
            assert 17 <= hh <= 20, it['publish_at_local']


def test_strong_days_are_used_only_when_close():
    # Wednesday: Thursday is within two days, so the Shorts wait for it
    planned = schedule.plan(ITEMS, start=date(2026, 12, 9))
    shorts = sorted(datetime.fromisoformat(i['publish_at']) for i in planned if i['kind'] == 'short')
    assert shorts[0].weekday() == 3, shorts[0]
    # Monday: no strong day within two days, so the next day's slot is taken (publish fast)
    planned = schedule.plan(ITEMS, start=date(2026, 12, 7))
    shorts = sorted(datetime.fromisoformat(i['publish_at']) for i in planned if i['kind'] == 'short')
    assert shorts[0].date() == date(2026, 12, 7), shorts[0]


# ------------------------------------------------------------------ scheduled upload
def _item():
    return {'title': 'Voyager 1 Ne Bolna Kyun Band Kar Diya?', 'description': 'Voyager 1 ka signal.', 'tags': []}


def test_publish_at_forces_private_and_sets_publishat():
    st = PY.build_metadata(_item(), 'public', '2026-12-10T17:30:00+05:30')['status']
    assert st['privacyStatus'] == 'private'
    assert st['publishAt'] == '2026-12-10T12:00:00Z'


def test_publish_at_in_the_past_is_refused():
    with pytest.raises(ValueError):
        PY.build_metadata(_item(), 'public', '2020-01-01T17:30:00+05:30')


def test_publish_at_without_timezone_is_refused():
    with pytest.raises(ValueError):
        PY.build_metadata(_item(), 'private', '2026-12-10T17:30:00')


def test_no_publish_at_leaves_privacy_alone():
    st = PY.build_metadata(_item(), 'private')['status']
    assert st['privacyStatus'] == 'private' and 'publishAt' not in st
