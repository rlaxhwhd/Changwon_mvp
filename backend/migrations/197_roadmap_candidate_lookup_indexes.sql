-- 0034 후보 조회: 과목마다 교과목명·교육과정 점조회(architecture-review §10-3). 추가 전용.
-- 0028 동기화는 표를 다시 만들지 않고 바뀐 행만 공개하므로 인덱스가 유지된다(187·196 ⑦ 과 같은 전제).
-- 롤백: DROP INDEX academic.ix_dc_v_subj_inf_curi_num; DROP INDEX academic.ix_dc_v_curri_inf_course;
SET LOCAL lock_timeout = '5s';
CREATE INDEX ix_dc_v_subj_inf_curi_num ON academic.dc_v_subj_inf (curi_num);
CREATE INDEX ix_dc_v_curri_inf_course ON academic.dc_v_curri_inf (curri_year, curi_num, dept_cd);
