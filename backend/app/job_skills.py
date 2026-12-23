"""강의별 역량(job_kg.course_skill)과 역량 포함 관계로 학생의 역량·부족 역량을 계산한다. 저장하지 않는다.

추천(job_graph)과 로드맵 생성(roadmap_generator)이 같은 강의 판정을 쓴다. 추천은 여기에 자격·활동 근거를 더 보고,
로드맵은 자격 목록을 모델에 따로 보낸다.
"""
from .roadmap_candidates import terms

# 수강 상태별 강도와 근거 수준별 신뢰도. 3 = 직접 가르침, 2 = 바탕 이론.
PASSED, ENROLLED = .7, .4
LEVEL_CONFIDENCE = {3: 1, 2: .6}
# 다른 역량에 포함돼 인정되는 역량은 직접 배운 것보다 약하게 본다.
COVERED = .8


def course_evidence(conn, uid):
    """(역량 근거 목록, 역량을 뽑아 둔 과목번호 집합). 이수했거나 이번 학기에 듣는 과목만 본다
    (roadmap_generator.academic_courses 와 같은 기준)."""
    (year, smt), _ = terms(conn.execute('SELECT now() AS t').fetchone()['t'])
    rows = conn.execute('''SELECT t.curi_num,s.curi_nm AS name,t.passed,k.skill_key,k.level,k.excerpt FROM (
        SELECT c.curi_num,bool_or(COALESCE(c.passed,false)) AS passed FROM dc.roadmap_student_course c
         WHERE c.intg_uid=%s AND (c.passed OR (c.year=%s AND c.smt=%s AND c.finish_yn IS DISTINCT FROM 'Y')) GROUP BY 1) t
      JOIN job_kg.current_course p USING(curi_num)
      JOIN LATERAL (SELECT x.curi_nm FROM dc.roadmap_subject x WHERE x.curi_num=t.curi_num
                     ORDER BY (x.use_yn='Y') DESC,x.curi_nm LIMIT 1) s ON true
      LEFT JOIN job_kg.current_course_skill k USING(curi_num) ORDER BY t.curi_num,k.skill_key''', (uid, str(year), str(smt))).fetchall()
    return [{'skill_key': r['skill_key'], 'strength': PASSED if r['passed'] else ENROLLED,
             'evidence_ref': ' '.join(r['name'].split())[:100], 'confidence': LEVEL_CONFIDENCE[r['level']],
             'excerpt': r['excerpt']} for r in rows if r['skill_key'] and (r['name'] or '').strip()], {r['curi_num'] for r in rows}


def skill_covers(conn):
    """{역량: [포함하는 역량…]}"""
    found = {}
    for row in conn.execute('SELECT skill_key,covers_key FROM job_kg.current_skill_cover ORDER BY 1,2').fetchall():
        found.setdefault(row['skill_key'], []).append(row['covers_key'])
    return found


def with_covered(items, covers):
    """근거마다 그 역량이 포함하는 역량의 근거를 더한다(한 단계만 — 이어 붙이면 뜻이 멀어진다)."""
    return items + [{**item, 'skill_key': key, 'confidence': round(item['confidence'] * COVERED, 3)}
                    for item in items for key in covers.get(item['skill_key'], [])]


def target_focus(conn, uid, role):
    """목표 직무의 요구 역량을 확인됨·부족으로 가른다. 그래프에 없는 직무(직접 입력)면 None."""
    rows = conn.execute('''SELECT skill_key,skill_name,required FROM job_kg.current_requirements
      WHERE job_name=%s ORDER BY required DESC,importance DESC,skill_name''', ((role or '').strip(),)).fetchall()
    if not rows:
        return None
    covers = skill_covers(conn)
    sources = {}
    for item in sorted(with_covered(course_evidence(conn, uid)[0], covers),
                       key=lambda i: (-i['strength'] * i['confidence'], i['evidence_ref'])):
        sources.setdefault(item['skill_key'], item['evidence_ref'])
    return {'skills': {r['skill_key']: {'name': r['skill_name'], 'required': r['required'],
                                        'source': sources.get(r['skill_key'])} for r in rows}, 'covers': covers}


def course_tags(conn, focus, refs):
    """{과목번호: [{name, gap, required, level, excerpt}…]} — 후보 강의가 가르치는 목표 직무 역량. 부족·필수·직접 순.
    이미 갖춘 역량은 직접(3) 가르치는 강의만 단다 — 바탕 이론만 겹치는 교양이 「더 깊게」로 추천되지 않게."""
    tags = {}
    for row in conn.execute('''SELECT curi_num,skill_key,level,excerpt FROM job_kg.current_course_skill
      WHERE curi_num=ANY(%s) ORDER BY curi_num,level DESC,skill_key''', (list(refs),)).fetchall():
        for key in (row['skill_key'], *focus['covers'].get(row['skill_key'], [])):
            skill, found = focus['skills'].get(key), tags.setdefault(row['curi_num'], {})
            if skill and key not in found and (skill['source'] is None or row['level'] == 3):
                found[key] = {'name': skill['name'], 'gap': skill['source'] is None, 'required': skill['required'],
                              'level': row['level'], 'excerpt': row['excerpt']}
    return {ref: sorted(found.values(), key=lambda t: (not t['gap'], not t['required'], -t['level'], t['name']))
            for ref, found in tags.items() if found}
