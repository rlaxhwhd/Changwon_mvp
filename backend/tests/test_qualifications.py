"""Qualification transactions against the isolated PostgreSQL test database."""
from datetime import date
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from psycopg.errors import ForeignKeyViolation

from app.db import pool
from app import qualifications as q


def png():
    data = BytesIO()
    Image.new('RGB', (2, 2), 'white').save(data, format='PNG')
    return data.getvalue()


def actors(conn):
    student = conn.execute('SELECT intg_uid FROM dc.student ORDER BY intg_uid LIMIT 1').fetchone()['intg_uid']
    admin = conn.execute("SELECT intg_uid FROM dc.person WHERE alias='system-admin'").fetchone()['intg_uid']
    return student, {'intg_uid': admin}


def test_source_catalog_contract_and_tier_integrity(client):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        rows = q.queue(user={}, conn=conn)['catalog']
        assert sum(r['source_row'] is not None for r in rows) == 220
        assert conn.execute('SELECT count(*) AS n FROM dc.qualification_source').fetchone()['n'] == 167
        for row in rows:
            q.Catalog.model_validate(row)
            assert 'goal_key' not in row
        source = next(r for r in rows if r['source_row'] is not None)
        wrong = '2군' if source['tier'] == '1군' else '1군'
        with pytest.raises(HTTPException) as error:
            q.save_catalog(conn, q.Catalog(**{**source, 'issuer': 'Test issuer', 'tier': wrong}))
        assert error.value.status_code == 422
        with pytest.raises(ForeignKeyViolation), conn.transaction():
            conn.execute('UPDATE dc.qualification SET tier=%s WHERE id=%s', (wrong, source['id']))


def test_submit_approve_revoke_and_private_evidence(client):
    files = []
    try:
        with pool.connection() as conn, conn.transaction(force_rollback=True):
            uid, admin = actors(conn)
            label = 'Test qualification ' + uuid4().hex
            body = q.Submission(kind='CERTIFICATE', label=label, issuer='Test issuer', acquired=date(2020, 1, 1))
            rid = q.submit(conn, uid, body, png())['id']
            file_id = conn.execute('SELECT file_id FROM dc.qualification_request WHERE id=%s', (rid,)).fetchone()['file_id']
            files.append(file_id)
            assert q.evidence(conn, rid, uid).media_type == 'image/png'
            with pytest.raises(HTTPException) as denied:
                q.evidence(conn, rid, uid + '-other')
            assert denied.value.status_code == 404
            catalog = q.Catalog(kind='CERTIFICATE', label=label, issuer='Test issuer', tier='2군')
            assert q.review(rid, q.Decision(action='APPROVED', catalog=catalog), admin, conn)['status'] == 'APPROVED'
            assert conn.execute('SELECT count(*) AS n FROM dc.verified_award WHERE student_uid=%s AND qualification_id=(SELECT qualification_id FROM dc.qualification_request WHERE id=%s)', (uid, rid)).fetchone()['n'] == 1
            with pytest.raises(HTTPException) as stale:
                q.review(rid, q.Decision(action='APPROVED', catalog=catalog), admin, conn)
            assert stale.value.status_code == 409
            q.review(rid, q.Decision(action='REVOKED', reason='Test correction'), admin, conn)
            assert conn.execute('SELECT array_agg(status ORDER BY created,status) AS states FROM dc.qualification_event WHERE request_id=%s', (rid,)).fetchone()['states'] == ['APPROVED', 'PENDING', 'REVOKED']
            assert conn.execute('SELECT count(*) AS n FROM dc.verified_award WHERE student_uid=%s AND qualification_id=(SELECT qualification_id FROM dc.qualification_request WHERE id=%s)', (uid, rid)).fetchone()['n'] == 0
    finally:
        for file_id in files:
            q.location(file_id).unlink(missing_ok=True)


def test_proof_name_and_declared_mime_must_match_bytes(client):
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        uid, _ = actors(conn)
        def attempt(data, name, declared=''):
            body = q.Submission(kind='CERTIFICATE', label='Test qualification ' + uuid4().hex,
                                issuer='Test issuer', acquired=date(2020, 1, 1), name=name)
            with pytest.raises(HTTPException) as error, conn.transaction():
                q.submit(conn, uid, body, data, declared)
            assert error.value.status_code == 422
        attempt(png(), 'shell.php.png')
        attempt(png(), 'proof.pdf')
        attempt(png(), 'proof.jsp')
        attempt(png(), 'proof.png', 'text/html')
        attempt(png(), 'proof.png', 'application/pdf')
        attempt(b'<?php system($_GET[1]); ?>', 'proof.pdf', 'application/pdf')
        assert conn.execute('SELECT count(*) AS n FROM dc.qualification_request WHERE student_uid=%s AND label LIKE %s',
                            (uid, 'Test qualification %')).fetchone()['n'] == 0


def test_language_approval_limits_expiration_and_grade(client):
    file_id = None
    try:
        with pool.connection() as conn, conn.transaction(force_rollback=True):
            uid, admin = actors(conn)
            label = 'Test language ' + uuid4().hex
            rid = q.submit(conn, uid, q.Submission(kind='LANGUAGE', label=label, score='IH', acquired=date(2020, 1, 1), expires=date(2025, 1, 1)), png())['id']
            file_id = conn.execute('SELECT file_id FROM dc.qualification_request WHERE id=%s', (rid,)).fetchone()['file_id']
            catalog = q.Catalog(kind='LANGUAGE', label=label, grades=['IL', 'IM', 'IH', 'AL'], months=24)
            q.review(rid, q.Decision(action='APPROVED', catalog=catalog), admin, conn)
            assert conn.execute('SELECT expires FROM dc.qualification_request WHERE id=%s', (rid,)).fetchone()['expires'] == date(2022, 1, 1)
            assert conn.execute("SELECT dc.award_meets('IM', ARRAY['IL','IM','IH','AL'], 'IH') AS ok").fetchone()['ok']
            assert not conn.execute("SELECT dc.award_meets('AL', ARRAY['IL','IM','IH','AL'], 'IH') AS ok").fetchone()['ok']
    finally:
        if file_id:
            q.location(file_id).unlink(missing_ok=True)


def test_goal_guard_read_only_contract(client):
    with pool.connection() as conn:
        known = conn.execute("SELECT * FROM dc.qualification_goal('정보처리기사 취득')").fetchall()
        assert len(known) == 1 and known[0]['qid'] and known[0]['category'] == 'CERTIFICATE'
        unknown = conn.execute("SELECT * FROM dc.qualification_goal('미등록검증용산업기사 취득')").fetchall()
        assert unknown == [dict(qid=None, category='CERTIFICATE', target='', grades=[])]
        language = conn.execute("SELECT * FROM dc.qualification_goal('TOEIC 850점 이상')").fetchall()
        assert len(language) == 1 and language[0]['category'] == 'LANGUAGE' and language[0]['target'] == '850'
        for title in ('진로 탐색 활동', '', None):
            assert conn.execute('SELECT * FROM dc.qualification_goal(%s)', (title,)).fetchall() == []
        # Every represented student has exactly one effective row per stored item.
        counts = conn.execute('''SELECT count(*) AS n FROM (
          SELECT i.student_uid,count(*) AS actual,
            (SELECT count(*) FROM dc.roadmap_effective(i.student_uid,now())) AS effective
          FROM dc.roadmap_item i GROUP BY i.student_uid
          ) x WHERE actual<>effective''').fetchone()
        assert counts['n'] == 0


def test_effective_roadmap_unknown_approval_and_revocation(client):
    file_id = None
    try:
        with pool.connection() as conn, conn.transaction(force_rollback=True):
            item = conn.execute("SELECT student_uid,id FROM dc.roadmap_item WHERE axis='GROWTH' AND origin_code='BASE' AND link_kind IS NULL LIMIT 1").fetchone()
            assert item, 'Requires seeded growth roadmap item'
            uid = item['student_uid']
            _, admin = actors(conn)
            label = '검증' + uuid4().hex + '산업기사'
            conn.execute('UPDATE dc.roadmap_item SET title=%s WHERE student_uid=%s AND id=%s', (label, uid, item['id']))
            def state():
                return conn.execute('SELECT qid,category,effective_status FROM dc.roadmap_effective(%s,now()) WHERE (item).id=%s', (uid, item['id'])).fetchone()
            assert state() == dict(qid=None, category='CERTIFICATE', effective_status='TODO')
            rid = q.submit(conn, uid, q.Submission(kind='CERTIFICATE', label=label, issuer='Test issuer', acquired=date(2020, 1, 1)), png())['id']
            file_id = conn.execute('SELECT file_id FROM dc.qualification_request WHERE id=%s', (rid,)).fetchone()['file_id']
            q.review(rid, q.Decision(action='APPROVED', catalog=q.Catalog(kind='CERTIFICATE', label=label, issuer='Test issuer', tier='2군')), admin, conn)
            approved = state()
            assert approved['qid'] and approved['effective_status'] == 'DONE'
            conn.execute('UPDATE dc.qualification SET active=false WHERE id=%s', (approved['qid'],))
            assert state()['effective_status'] == 'DONE'
            q.review(rid, q.Decision(action='REVOKED', reason='Test correction'), admin, conn)
            assert state()['effective_status'] == 'TODO'
    finally:
        if file_id:
            q.location(file_id).unlink(missing_ok=True)
