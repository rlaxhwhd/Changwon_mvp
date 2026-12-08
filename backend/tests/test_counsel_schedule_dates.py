"""상담 가능 시간대의 날짜별 예외(0036 · 마이그레이션 202).

현행 「스케줄 등록」 팝업의 일·주 적용기간을 옮겼다. 예외가 있는 날은 그 구간만, 없는 날은 요일 규칙.
모든 쓰기는 db 픽스처의 트랜잭션 안에서 하고 끝에 롤백한다.
"""
from datetime import date, timedelta

from test_api import headers
from test_counsel_slot_capacity import FULL, book, check_slot, next_monday, open_hours, others, refused, slot, uid
from test_psych_referrals import db  # noqa: F401

PATH = '/api/v1/counsel-schedules/career_kim'
HEAD = headers('career_kim')
OUTSIDE = '담당자의 가능 시간대 밖입니다.'


def current(client):
    return client.get(PATH, headers=HEAD).json()


def put_dates(client, dates, slots, version=None):
    body = {'expectedVersion': current(client)['version'] if version is None else version,
            'dates': [d.isoformat() if isinstance(d, date) else d for d in dates], 'slots': slots}
    return client.put(PATH + '/dates', headers=HEAD, json=body)


def public(client, day):
    items = client.get(f'/api/v1/counsel-slots?startDate={day}&days=1', headers=headers('chaewon')).json()['items']
    return {i['start']: i['available'] for i in items if i['staffId'] == 'career_kim'}


def test_save_dto_and_reset(client, db):
    day = next_monday()
    open_hours(db, uid(db, 'career_kim'), 1)
    saved = put_dates(client, [day, day + timedelta(days=1)], [{'start': '10:00', 'end': '12:00', 'capacity': 3}])
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert set(body) == {'version', 'available', 'excluded', 'dates'}
    assert body['dates'][0] == {'date': day.isoformat(), 'slots': [{'start': '10:00', 'end': '12:00', 'capacity': 3}]}
    assert [d['date'] for d in body['dates']] == [day.isoformat(), (day + timedelta(days=1)).isoformat()]
    assert current(client)['dates'] == body['dates']
    reset = put_dates(client, [day], None)
    assert reset.status_code == 200, reset.text
    assert [d['date'] for d in reset.json()['dates']] == [(day + timedelta(days=1)).isoformat()]


def test_closed_day_blocks_public_slots_and_check(client, db):
    staff, day = uid(db, 'career_kim'), next_monday()
    open_hours(db, staff, 2)
    assert public(client, day)['13:00'] is True
    assert put_dates(client, [day], []).status_code == 200  # 그날 휴무
    assert current(client)['dates'][0]['slots'] == []
    assert not any(public(client, day).values())
    student, = others(db, staff, 1)
    assert refused(db, staff, student, slot(day, '13:00', '14:00')) == OUTSIDE
    # 다음 주 같은 요일은 요일 규칙 그대로.
    assert public(client, day + timedelta(days=7))['13:00'] is True


def test_override_capacity_replaces_weekday_rule(client, db):
    staff, day = uid(db, 'career_kim'), next_monday()
    open_hours(db, staff, 1)  # 월 13~16시 1명
    assert put_dates(client, [day], [{'start': '09:00', 'end': '11:00', 'capacity': 2}]).status_code == 200
    hours = public(client, day)
    assert hours['09:00'] and hours['10:00'] and not hours['13:00']
    a, b, c = others(db, staff, 3)
    book(db, staff, a, day, '09:00', '10:00')
    check_slot(db, staff, b, slot(day, '09:00', '10:00'))
    book(db, staff, b, day, '09:00', '10:00')
    assert refused(db, staff, c, slot(day, '09:00', '10:00')) == FULL
    assert refused(db, staff, c, slot(day, '13:00', '14:00')) == OUTSIDE


def test_override_applies_without_weekday_rows_and_keeps_exclusions(client, db):
    staff, day = uid(db, 'career_kim'), next_monday()
    db.execute("DELETE FROM dc.counsel_schedule_slot WHERE staff_uid=%s", (staff,))
    assert public(client, day)['15:00'] is True  # 요일 가능 시간대 없음 = 전부 1명
    assert put_dates(client, [day], [{'start': '09:00', 'end': '10:00', 'capacity': 1}]).status_code == 200
    hours = public(client, day)
    assert hours['09:00'] is True and hours['15:00'] is False
    # 제한 시간(EXCLUDED)은 날짜 예외가 있어도 그대로 막는다.
    db.execute('''INSERT INTO dc.counsel_schedule_slot(id,staff_uid,kind,weekday,start_time,end_time)
      VALUES('ex-0036',%s,'EXCLUDED',1,'09:00','10:00')''', (staff,))
    assert public(client, day)['09:00'] is False


def test_version_is_shared_with_weekly_save(client, db):
    day = next_monday()
    stale = current(client)['version']
    assert put_dates(client, [day], [], version=stale).status_code == 200
    weekly = client.put(PATH + '/available', headers=HEAD, json={'expectedVersion': stale, 'slots': []})
    assert weekly.status_code == 409
    assert put_dates(client, [day], None, version=stale).status_code == 409


def test_validation(client, db):
    day = next_monday()
    ok = [{'start': '09:00', 'end': '10:00', 'capacity': 1}]
    yesterday = date.today() - timedelta(days=2)
    cases = [
        ([day, day], ok),
        ([yesterday], ok),
        ([yesterday], None),
        ([day], [{'start': '09:30', 'end': '10:30', 'capacity': 1}]),
        ([day], [{'start': '08:00', 'end': '10:00', 'capacity': 1}]),
        ([day], [{'start': '17:00', 'end': '19:00', 'capacity': 1}]),
        ([day], [{'start': '09:00', 'end': '11:00', 'capacity': 1}, {'start': '10:00', 'end': '12:00', 'capacity': 1}]),
        ([day], [{'start': '09:00', 'end': '10:00', 'capacity': 21}]),
        ([], ok),
        ([day + timedelta(days=i) for i in range(32)], ok),
    ]
    for dates, slots in cases:
        assert put_dates(client, dates, slots).status_code == 422, (dates[:2], slots)
    missing = client.put(PATH + '/dates', headers=HEAD, json={'expectedVersion': current(client)['version'], 'dates': [day.isoformat()]})
    assert missing.status_code == 422  # slots 키를 빠뜨리면 해제로 보지 않는다
    # 맞닿은 구간은 허용.
    assert put_dates(client, [day], [{'start': '09:00', 'end': '10:00', 'capacity': 1}, {'start': '10:00', 'end': '11:00', 'capacity': 2}]).status_code == 200


def test_permissions(client, db):
    day = next_monday().isoformat()
    body = {'expectedVersion': 0, 'dates': [day], 'slots': []}
    assert client.put('/api/v1/counsel-schedules/career_park/dates', headers=HEAD, json=body).status_code == 404
    assert client.put(PATH + '/dates', headers=headers('chaewon'), json=body).status_code in (401, 403)
