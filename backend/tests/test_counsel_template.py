from test_api import headers
from test_psych_referrals import db  # noqa: F401
from test_counsel_roadmap_completion import draft, template  # noqa: F401
from uuid import uuid4
import pytest
from app.gates import diagnosis_gate


from counsel_test_support import counsel_form as form, generated_journal


def complete(client, draft, data=None, **changes):
    request_id, plan = draft
    body = dict(expectedVersion=1, expectedRecordVersion=0, template=data or form(),
                summary='ignored client summary', comment='PUBLIC COMMENT',
                expectedRoadmapVersion=plan['roadmapVersion'], expectedRoadmapLockVersion=plan['version'])
    body.update(changes)
    if body.get('template'):
        body['template'] = generated_journal(request_id, body['template'])
    return client.post(f'/api/v1/counsel-requests/{request_id}/complete', headers=headers('career_kim'), json=body)


def test_template_draft_conflict_and_student_privacy(client, db, draft):
    request_id, _ = draft
    path=f'/api/v1/counsel-requests/{request_id}/record'
    body=dict(expectedVersion=0, summary='ignored', comment='PUBLIC COMMENT', status='작성중', template=form())
    before=db.execute("SELECT count(*) AS n FROM dc.student_type_event WHERE source='counsel'").fetchone()['n']
    saved=client.put(path,headers=headers('career_kim'),json=body)
    assert saved.status_code==200, saved.text
    record=saved.json()
    assert record['template']=={**form(),'legacySummary':''}
    assert 'PRIVATE PROGRAM NOTES' in record['summary']
    assert db.execute("SELECT count(*) AS n FROM dc.student_type_event WHERE source='counsel'").fetchone()['n']==before
    assert client.put(path,headers=headers('career_kim'),json=body).status_code==409
    assert complete(client,draft).status_code==409  # form opened before another editor saved
    response=complete(client,draft,expectedRecordVersion=record['version'])
    assert response.status_code==200,response.text
    student=db.execute('SELECT p.alias FROM dc.counsel_request r JOIN dc.person p ON p.intg_uid=r.student_uid WHERE r.id=%s',(request_id,)).fetchone()['alias']
    public=client.get('/api/v1/counsel-records',headers=headers(student)).json()
    shown=next(r for r in public['items'] if r['requestId']==request_id)
    # 2026-12-22: 학생도 상담일지를 본다 — AI 상담일지만 학생 비공개다.
    assert 'PRIVATE PROGRAM NOTES' in shown['summary'] and shown['template']['program']['content']=='PRIVATE PROGRAM NOTES'
    assert 'aiJournal' not in shown['template'] and 'aiJournalRunId' not in shown['template']
    assert shown['comment']=='PUBLIC COMMENT'
    assert 'Synthetic reviewed counseling journal' not in str(public)
    events=client.get('/api/v1/counsel-events',params={'requestId':request_id},headers=headers(student))
    assert 'PRIVATE PROGRAM NOTES' not in events.text
    assert client.get(f'/api/v1/counsel-requests/{request_id}/record-context',headers=headers(student)).status_code==403
    assert client.put(path,headers=headers(student),json=body).status_code==403


def test_latest_diagnosis_does_not_override_counsel_type(client, db, draft):
    response=complete(client,draft)
    assert response.status_code==200,response.text
    request_id,_=draft
    uid=db.execute('SELECT student_uid FROM dc.counsel_request WHERE id=%s',(request_id,)).fetchone()['student_uid']
    db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source,decided_at) VALUES (%s,'T4','diagnosis',now()+interval '1 second')",(uid,))
    assert db.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s',(uid,)).fetchone()['student_type']=='T2'
    assert db.execute('SELECT student_type FROM dc.student_list WHERE intg_uid=%s',(uid,)).fetchone()['student_type']=='T2'
    context=client.get(f'/api/v1/counsel-requests/{request_id}/record-context',headers=headers('career_kim')).json()
    assert context['diagnosisType']=='T4'
    assert context['record']['template']['finalType']=='T2'
    # Downstream gating uses the counseling type, not the more recent diagnosis.
    gate_type,_=diagnosis_gate(db,uid)
    assert gate_type['code']=='T2'
    record=context['record']
    changed=form('T3')
    path=f'/api/v1/counsel-requests/{request_id}/record'
    edit=dict(expectedVersion=record['version'],summary='Notes',comment='Revised public comment',status='완료',template=changed)
    assert client.put(path,headers=headers('career_kim'),json=edit).status_code==409
    edit['template']=generated_journal(request_id,form('T2'))
    assert client.put(path,headers=headers('career_kim'),json=edit).status_code==200
    assert db.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s',(uid,)).fetchone()['student_type']=='T2'


def test_general_track_cannot_write_care7_assessment(client,db,draft):
    request_id,_=draft
    db.execute("UPDATE dc.counsel_request SET care_track='general' WHERE id=%s",(request_id,))
    path=f'/api/v1/counsel-requests/{request_id}/record'
    body=dict(expectedVersion=0,summary='Notes',comment='Comment',status='작성중',template=form())
    assert client.put(path,headers=headers('career_kim'),json=body).status_code==422
    body['template']['finalType']=None
    response=client.put(path,headers=headers('career_kim'),json=body)
    assert response.status_code==200,response.text
    assert response.json()['template']['qualitative'] == body['template']['qualitative']
    body['expectedVersion']=response.json()['version']
    response=client.put(path,headers=headers('career_park'),json=body)
    assert response.status_code==200,response.text
    body['expectedVersion']=response.json()['version']
    # 심리상담사는 진로취업 상담 기록을 보지 못한다(2026-10-21 사용자 지시).
    assert client.put(path,headers=headers('psych_lee'),json=body).status_code==404


def test_new_care7_counsel_requires_retest_then_updates_type(client,db,draft):
    assert complete(client,draft).status_code==200
    old_id,_=draft
    new_id=str(uuid4())
    db.execute('''INSERT INTO dc.counsel_request(id,student_uid,counselor_uid,type_code,legacy_type,care_track,status_code,
      method_code,topic,requested_at,slot_date,slot_start,slot_end,place,intake,snapshot,source_payload)
      SELECT %s,student_uid,counselor_uid,type_code,legacy_type,care_track,'CONFIRMED',method_code,topic,now(),
      slot_date,slot_start,slot_end,place,intake,snapshot,source_payload FROM dc.counsel_request WHERE id=%s''',(new_id,old_id))
    uid=db.execute('SELECT student_uid FROM dc.counsel_request WHERE id=%s',(new_id,)).fetchone()['student_uid']
    db.execute('UPDATE dc.roadmap SET counsel_request_id=%s WHERE student_uid=%s',(new_id,uid))
    body=dict(expectedVersion=1,expectedRecordVersion=0,template=form('T3'),summary='Notes',comment='Public')
    body['template']=generated_journal(new_id,body['template'])
    path=f'/api/v1/counsel-requests/{new_id}/complete'
    response=client.post(path,headers=headers('career_kim'),json=body)
    assert response.status_code==409,response.text
    assert db.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s',(uid,)).fetchone()['student_type']=='T2'
    db.execute("INSERT INTO dc.student_type_event(student_uid,student_type,source,decided_at) VALUES (%s,'T4','diagnosis',clock_timestamp())",(uid,))
    assert db.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s',(uid,)).fetchone()['student_type']=='T2'
    # A type event alone is not a completed retest. The new contract requires
    # an actual completed Core attempt, including when the result type is unchanged.
    assert client.post(path,headers=headers('career_kim'),json=body).status_code==409
    db.execute('''INSERT INTO dc.diagnosis_attempt(id,student_uid,test_id,attempt_no,status_code,started_at,completed_at,payload)
      SELECT %s,%s,'ccore',COALESCE(max(attempt_no),0)+1,'DONE',clock_timestamp(),clock_timestamp(),'{}'::jsonb
      FROM dc.diagnosis_attempt WHERE student_uid=%s AND test_id='ccore' ''',(str(uuid4()),uid,uid))
    response=client.post(path,headers=headers('career_kim'),json=body)
    assert response.status_code==200,response.text
    assert db.execute('SELECT student_type FROM dc.current_student_type WHERE student_uid=%s',(uid,)).fetchone()['student_type']=='T3'


@pytest.mark.parametrize('missing',['finalType','program','application','all'])
def test_completion_rejects_missing_selected_content_or_type(client,db,draft,missing):
    value=form()
    if missing=='finalType': value['finalType']=None
    elif missing=='all':
        value['program']['selected']=False
        value['application']['selected']=False
    else: value[missing]['content']='   '
    response=complete(client,draft,value)
    assert response.status_code==422,response.text
    assert db.execute('SELECT status_code FROM dc.counsel_request WHERE id=%s',(draft[0],)).fetchone()['status_code']=='CONFIRMED'


@pytest.mark.parametrize('missing',['motivation','employmentWill','feasibility','communication','selfUnderstanding','comment','template'])
def test_required_assessment_and_comment_on_both_write_routes(client,db,draft,missing):
    value=form()
    if missing in value['qualitative']: del value['qualitative'][missing]
    changes={'comment':'   '} if missing=='comment' else {}
    if missing=='template': changes['template']=None
    assert complete(client,draft,value,**changes).status_code==422
    body=dict(expectedVersion=0,summary='Notes',comment='Public',template=value,status='완료')
    body.update(changes)
    path=f'/api/v1/counsel-requests/{draft[0]}/record'
    assert client.put(path,headers=headers('career_kim'),json=body).status_code==422
    body['status']='작성중'
    assert client.put(path,headers=headers('career_kim'),json=body).status_code==200


def test_topic_notes_keep_answered_topics_only(client, draft):
    # 유형별 상담질문(2026-10-27) — 상담사가 주제별로 적은 답변만 남기고, 주제 코드가 아니면 거부한다.
    request_id, _ = draft
    path = f'/api/v1/counsel-requests/{request_id}/record'
    body = dict(expectedVersion=0, summary='ignored', comment='PUBLIC COMMENT', status='작성중',
                template={**form(), 'topicNotes': {'A05': ' 목표 진로 두 가지를 비교함 ', 'A06': '  '}})
    assert client.put(path, headers=headers('career_kim'), json={**body, 'template': {**body['template'], 'topicNotes': {'Z99': 'x'}}}).status_code == 422
    saved = client.put(path, headers=headers('career_kim'), json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()['template']['topicNotes'] == {'A05': '목표 진로 두 가지를 비교함'}


def test_journal_attachments_are_staff_only(client, db, draft):
    from security_fixtures import pdf_bytes
    from app import files
    request_id, _ = draft
    path=f'/api/v1/counsel-requests/{request_id}/attachments'
    student=db.execute('SELECT p.alias FROM dc.counsel_request r JOIN dc.person p ON p.intg_uid=r.student_uid WHERE r.id=%s',(request_id,)).fetchone()['alias']
    upload=client.post(f'/api/v1/counsel-files?requestId={request_id}&name=journal.pdf',headers={**headers('career_kim'),'Content-Type':'application/octet-stream'},content=pdf_bytes())
    assert upload.status_code==201,upload.text
    file_id=upload.json()['id']
    try:
        assert upload.json()['downloadUrl']=='/api/v1/counsel-files/'+file_id
        assert [f['id'] for f in client.get(path,headers=headers('career_kim')).json()['items']]==[file_id]
        assert client.get('/api/v1/counsel-files/'+file_id,headers=headers('career_kim')).status_code==200
        # 학생은 첨부 목록·본문·업로드 모두 막힌다.
        assert client.get(path,headers=headers(student)).status_code==403
        assert client.get('/api/v1/counsel-files/'+file_id,headers=headers(student)).status_code==403
        assert client.post(f'/api/v1/counsel-files?requestId={request_id}&name=x.pdf',headers={**headers(student),'Content-Type':'application/octet-stream'},content=pdf_bytes()).status_code==403
        # 교수 상담보고서 경로로는 진로취업 상담 첨부를 받지 못한다.
        assert client.get('/api/v1/professor-counsel-files/'+file_id,headers=headers('cse-1')).status_code in (403,404)
        assert 'journal.pdf' not in client.get('/api/v1/counsel-events',params={'requestId':request_id},headers=headers(student)).text
        assert client.delete(f'{path}/{file_id}',headers=headers('career_kim')).status_code==204
        assert client.get(path,headers=headers('career_kim')).json()['items']==[]
        assert client.get('/api/v1/counsel-files/'+file_id,headers=headers('career_kim')).status_code==404
    finally:
        files.location(file_id).unlink(missing_ok=True)
