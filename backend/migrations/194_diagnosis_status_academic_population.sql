-- 0032 C (2026-12-02 사용자 지시): 진단현황 대상 = 학사 학생 전체(로그인 여부 무관). 재학 한정은 API(diagnosis.conditions)가
-- student_contact.ENROLLED 로 건다 — 권유 대상 확인(nudge)은 학적 무관 그대로라 뷰에 리터럴을 굽지 않는다.
-- 앞 15열은 115 정의의 이름·순서·타입 그대로, 끝에 hofc_sta_cd·has_account 를 더한다(CREATE OR REPLACE 는 뒤에만 추가 가능).
-- dc.student_list 를 거치지 않는다 — 행마다 돌던 GPA·로드맵 진척·건수 서브쿼리가 빠진다.
-- 학년·학적 식은 app/student_contact.py ACADEMIC_GRADE·ACADEMIC_STATUS 와 같다. 소속은 학생관리 전체와 같은 '소속 미등록'.
CREATE OR REPLACE VIEW dc.diagnosis_status AS
SELECT a.intg_uid::text AS intg_uid,p.alias,a.name,a.student_no,
 COALESCE(NULLIF(a.dept_name,''),'소속 미등록') AS major_label,
 CASE WHEN a.stu_schgr ~ '^[0-9]{1,2}$' THEN a.stu_schgr::int END AS grade,
 CASE a.hofc_sta_cd WHEN '0001' THEN '재학' WHEN '0002' THEN '휴학'
   WHEN '0003' THEN '수료' WHEN '0004' THEN '제적' WHEN '0005' THEN '졸업' ELSE '미상' END AS enrollment_status,
 t.test_id,c.label AS test_name,d.id AS attempt_id,COALESCE(d.status_code,'NOT_STARTED') AS status_code,
 COALESCE(d.attempt_no,0) AS attempt_no,d.started_at,d.completed_at,d.payload->>'resultSummary' AS result_summary,
 a.hofc_sta_cd::text AS hofc_sta_cd,p.intg_uid IS NOT NULL AS has_account
FROM dc.student_login_source a
LEFT JOIN dc.person p ON p.intg_uid=a.intg_uid::text AND p.kind='STUDENT'
LEFT JOIN dc.current_student_type ty ON ty.student_uid=a.intg_uid::text
LEFT JOIN dc.student_type_rule r ON r.code=ty.student_type
CROSS JOIN LATERAL (SELECT 'ccore'::text AS test_id UNION SELECT lower(r.follow_up_test) WHERE r.follow_up_test IS NOT NULL) t
JOIN dc.code_item c ON c.group_code='DIAGNOSIS_TEST' AND c.code=upper(t.test_id)
LEFT JOIN dc.current_diagnosis_attempt d ON d.student_uid=a.intg_uid::text AND d.test_id=t.test_id;
