-- Astra approved rev 2. App rollback leaves history and content intact.
-- Banners must never appear in older clients' main_popup queries.
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE dc.main_banner (
 LIKE dc.main_popup INCLUDING DEFAULTS INCLUDING CONSTRAINTS,
 PRIMARY KEY (id)
);
CREATE INDEX ix_banner_live ON dc.main_banner(sort_order,id) WHERE active;
CREATE INDEX ix_banner_order ON dc.main_banner(sort_order,id);
CREATE INDEX ix_popup_order ON dc.main_popup(sort_order,id);

CREATE TABLE dc.portal_post (
 id uuid PRIMARY KEY,
 kind text NOT NULL CHECK (kind IN ('board','promotion')),
 title text NOT NULL CHECK (btrim(title) <> '' AND length(title) <= 150),
 body text NOT NULL CHECK (btrim(body) <> '' AND length(body) <= 5000),
 active boolean NOT NULL DEFAULT false,
 sort_order integer NOT NULL DEFAULT 0,
 starts_at date, ends_at date, CHECK (starts_at <= ends_at),
 version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_portal_post_live ON dc.portal_post(kind,sort_order,id) WHERE active;
CREATE INDEX ix_portal_post_order ON dc.portal_post(kind,sort_order,id);

CREATE TABLE dc.portal_content_event (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 actor_uid text NOT NULL REFERENCES dc.person,
 popup_id text REFERENCES dc.main_popup,
 banner_id text REFERENCES dc.main_banner,
 post_id uuid REFERENCES dc.portal_post,
 CHECK (num_nonnulls(popup_id,banner_id,post_id)=1),
 action text NOT NULL CHECK (action IN ('CREATE','UPDATE')),
 before_value jsonb, after_value jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_content_popup_history ON dc.portal_content_event(popup_id,created_at,id) WHERE popup_id IS NOT NULL;
CREATE INDEX ix_content_banner_history ON dc.portal_content_event(banner_id,created_at,id) WHERE banner_id IS NOT NULL;
CREATE INDEX ix_content_post_history ON dc.portal_content_event(post_id,created_at,id) WHERE post_id IS NOT NULL;
CREATE TRIGGER portal_content_event_immutable BEFORE UPDATE OR DELETE ON dc.portal_content_event
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
GRANT SELECT,INSERT,UPDATE ON dc.main_popup,dc.main_banner,dc.portal_post TO dc_app;
REVOKE ALL ON dc.portal_content_event FROM dc_app;
GRANT INSERT ON dc.portal_content_event TO dc_app;
