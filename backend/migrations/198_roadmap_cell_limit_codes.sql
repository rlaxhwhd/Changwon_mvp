-- 로드맵 AI 생성이 고르는 칸 수의 최소·최대(시스템관리 → 코드관리). 운영 설정값이며 학생 데이터가 아니다.
-- 상한은 DB 트리거 dc.roadmap_shape_valid 범위(IAP 0~5·CORE 0~8) 안에서만 저장된다(검사는 administration.save_item).
-- 이미 만든 로드맵에는 소급하지 않는다 — 새 생성·재생성부터 적용.
INSERT INTO dc.code_group(group_code,label,managed_by,fixed_codes,sort_order)
VALUES('ROADMAP_CELL_LIMIT','로드맵 · 추천 칸 수','OPERATIONAL',true,98);
INSERT INTO dc.code_item(group_code,code,label,sort_order,payload) VALUES
('ROADMAP_CELL_LIMIT','IAP_TOTAL','IAP · 비교과 전체',0,'{"min":0,"max":5}'),
('ROADMAP_CELL_LIMIT','IAP_UPCOMING','IAP · 비교과 예정',1,'{"min":0,"max":2}'),
('ROADMAP_CELL_LIMIT','CORE_TOTAL','핵심역량 · 전체',2,'{"min":0,"max":8}'),
('ROADMAP_CELL_LIMIT','CORE_MAJOR','핵심역량 · 전공 강의',3,'{"min":0,"max":8}'),
('ROADMAP_CELL_LIMIT','CORE_LIBERAL','핵심역량 · 교양 강의',4,'{"min":0,"max":8}'),
('ROADMAP_CELL_LIMIT','CORE_ECO','핵심역량 · 이뤄드림',5,'{"min":0,"max":3}');
