-- 236_counsel_survey.sql
-- 월별 상담 만족도 조사(2026-12-24 사용자 확정). 상담사가 월 1건씩 등록하고, 그 달에 진로취업상담을
-- 1회 이상 완료한 학생이 월마다 한 번 응답한다. 상담 건별 조사가 아니다.
--  · 양식(상담만족도.hwp)이 익명 조사라 「누가 냈는지」(participant)와 「무엇을 답했는지」(response·answer)를
--    잇는 열을 두지 않는다. 응답에는 시각·학적도 남기지 않는다.
--  · 문항은 코드관리(COUNSEL_SURVEY_AREA/ITEM)에서 등록 시점에 questions 로 복사한다 — 진행 중 조사의 문항은 바뀌지 않는다.
--  · 상태(예정·진행중·마감)는 저장하지 않고 응답 기간에서 파생한다.
-- 롤백: 응답이 없을 때만 네 테이블·메뉴·코드 그룹을 지운다. 응답이 생긴 뒤에는 새 마이그레이션으로 고친다.
SET LOCAL lock_timeout = '5s';

INSERT INTO dc.code_group(group_code,label,managed_by,fixed_codes,sort_order) VALUES
 ('COUNSEL_SURVEY_AREA','상담 만족도 영역','OPERATIONAL',true,100),
 ('COUNSEL_SURVEY_ITEM','상담 만족도 문항','OPERATIONAL',true,101);
INSERT INTO dc.code_item(group_code,code,label,sort_order) VALUES
 ('COUNSEL_SURVEY_AREA','RESERVE','예약 만족도',1),
 ('COUNSEL_SURVEY_AREA','SERVICE','서비스 만족도',2),
 ('COUNSEL_SURVEY_AREA','RESPONSE','대응 만족도',3),
 ('COUNSEL_SURVEY_AREA','AFTERCARE','사후관리 만족도',4),
 ('COUNSEL_SURVEY_AREA','OPINION','종합의견',5);
INSERT INTO dc.code_item(group_code,code,label,sort_order,up_group_code,up_code,payload) VALUES
 ('COUNSEL_SURVEY_ITEM','Q01','상담 예약을 위한 시스템(드림캐치) 및 절차를 이용하는 과정이 편리했습니까?',1,'COUNSEL_SURVEY_AREA','RESERVE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q02','본인이 희망하는 날짜와 시간에 맞춰 상담 일정을 예약하기가 수월했습니까?',2,'COUNSEL_SURVEY_AREA','RESERVE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q03','상담실의 물리적(책상, 청결도 등) 환경이 상담하기에 쾌적했습니까?',3,'COUNSEL_SURVEY_AREA','SERVICE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q04','상담사가 해당 분야에 대해 충분한 전문성을 갖추고 있다고 느꼈습니까?',4,'COUNSEL_SURVEY_AREA','SERVICE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q05','상담사는 귀하의 질문이나 고민에 대해 적극적으로 응대해주었습니까?',5,'COUNSEL_SURVEY_AREA','RESPONSE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q06','상담사의 태도는 친절하고 귀하의 상황에 충분히 경청해주었습니까?',6,'COUNSEL_SURVEY_AREA','RESPONSE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q07','상담 과정에서 제공된 설명이나 답변의 내용은 구체적이고 잘 이해가 되었습니까?',7,'COUNSEL_SURVEY_AREA','RESPONSE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q08','상담 종료 후, 향후 계획이나 추가 상담 안내에 대한 정보가 충분히 제공되었습니까?',8,'COUNSEL_SURVEY_AREA','AFTERCARE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q09','상담 이후 발생한 추가적인 문의 사항에 대한 피드백이나 답변이 만족스러웠습니까?',9,'COUNSEL_SURVEY_AREA','AFTERCARE','{"kind":"SCALE"}'),
 ('COUNSEL_SURVEY_ITEM','Q10','상담 이용 중 좋았던 점이나 개선이 필요한 사항이 있다면 자유롭게 작성해주세요.',10,'COUNSEL_SURVEY_AREA','OPINION','{"kind":"TEXT"}');

CREATE TABLE dc.counsel_survey (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  survey_month date NOT NULL UNIQUE CHECK (extract(day FROM survey_month) = 1),
  opens_on     date NOT NULL,
  closes_on    date NOT NULL,
  -- [{key,label,items:[{code,prompt,kind}]}] — 등록 시점 문항
  questions    jsonb NOT NULL CHECK (jsonb_typeof(questions) = 'array' AND jsonb_array_length(questions) > 0),
  version      integer NOT NULL DEFAULT 1 CHECK (version > 0),
  created_by   text NOT NULL REFERENCES dc.person(intg_uid),
  created_at   timestamptz NOT NULL DEFAULT now(),
  CHECK (opens_on >= survey_month),
  CHECK (closes_on >= opens_on)
);
CREATE TABLE dc.counsel_survey_participant (
  survey_id    bigint NOT NULL REFERENCES dc.counsel_survey(id),
  student_uid  text NOT NULL REFERENCES dc.student(intg_uid),
  submitted_on date NOT NULL,
  PRIMARY KEY (student_uid, survey_id)
);
CREATE INDEX counsel_survey_participant_survey ON dc.counsel_survey_participant(survey_id);
CREATE TABLE dc.counsel_survey_response (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),   -- 순번이면 제출 순서로 사람을 추정할 수 있다
  survey_id bigint NOT NULL REFERENCES dc.counsel_survey(id)
);
CREATE INDEX counsel_survey_response_survey ON dc.counsel_survey_response(survey_id);
CREATE TABLE dc.counsel_survey_answer (
  response_id uuid NOT NULL REFERENCES dc.counsel_survey_response(id),
  item_group  text NOT NULL DEFAULT 'COUNSEL_SURVEY_ITEM' CHECK (item_group = 'COUNSEL_SURVEY_ITEM'),
  item_code   text NOT NULL,
  value       smallint CHECK (value BETWEEN 1 AND 5),
  text_value  text CHECK (length(text_value) BETWEEN 1 AND 2000),
  PRIMARY KEY (response_id, item_code),
  FOREIGN KEY (item_group, item_code) REFERENCES dc.code_item(group_code, code),
  CHECK ((value IS NULL) <> (text_value IS NULL))
);

GRANT SELECT, INSERT, UPDATE, DELETE ON dc.counsel_survey TO dc_app;
GRANT SELECT, INSERT ON dc.counsel_survey_participant, dc.counsel_survey_response, dc.counsel_survey_answer TO dc_app;
GRANT USAGE, SELECT ON SEQUENCE dc.counsel_survey_id_seq TO dc_app;

-- 메뉴 — 학생(stu-counsel.5)·진로취업상담사(counsel.12)는 navConfig 배열 인덱스, 관리자 페이지는 이름 코드다.
INSERT INTO dc.menu(menu_code,parent_code,portal,label,route,sort_order) VALUES
 ('stu-counsel.5','stu-counsel','student','상담 만족도 조사','/counsel/satisfaction',5),
 ('counsel.12','counsel','admin','상담만족도 관리','/counsel/satisfaction',10),
 ('adm-counsel.satisfaction','adm-counsel','admin','상담만족도 관리','/counsel-mgmt/satisfaction',4);
INSERT INTO dc.menu_auth(menu_code,role_code) VALUES
 ('stu-counsel.5','student'), ('counsel.12','career'), ('adm-counsel.satisfaction','AUTH0006');
-- 열어 둔 메뉴관리 화면의 전체 치환이 새 권한을 지우지 못하게 역할 version 을 올린다(174·191 과 같다).
UPDATE dc.auth_role SET version = version + 1 WHERE role_code IN ('student','career','AUTH0006');
