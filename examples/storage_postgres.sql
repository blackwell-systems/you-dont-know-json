-- PostgreSQL 18 fixture. Use an isolated development database:
-- psql -X -v ON_ERROR_STOP=1 -f storage_postgres.sql
-- All fixture tables are temporary; transaction rolls back.
-- tag::table[]
BEGIN;
CREATE TEMP TABLE accounts (
    id text PRIMARY KEY,
    username text NOT NULL UNIQUE,
    email text,
    created_at timestamptz NOT NULL,
    revision bigint NOT NULL DEFAULT 0,
    profile jsonb NOT NULL CHECK (
        jsonb_typeof(profile) = 'object'
        AND coalesce(jsonb_typeof(profile->'bio'), 'null')
            IN ('null', 'string')
    )
) ON COMMIT DROP;
-- end::table[]
-- tag::load[]
INSERT INTO accounts(id, username, email, created_at, profile) VALUES
    ('user-a', 'alice', null, '2026-01-01T00:00:00Z',
     '{"bio":null,"skills":["Go"]}'),
    ('user-b', 'bob', null, '2026-01-02T00:00:00Z',
     '{"skills":["Python"]}'),
    ('user-c', 'carol', 'secret@example.org', '2026-01-03T00:00:00Z',
     '{"bio":"Hi","skills":["Go","Python"]}');
-- end::load[]

-- tag::representation[]
SELECT '{"bio":null,"bio":"Hi"}'::json::text AS original,
       '{"bio":null,"bio":"Hi"}'::jsonb AS decomposed;

SELECT '{"a":1,"b":2}'::jsonb = '{"b":2,"a":1}'::jsonb
       AS equal_values;
-- end::representation[]

-- tag::presence[]
SELECT id, profile ? 'bio' AS has_bio,
       jsonb_typeof(profile->'bio') AS kind,
       profile->>'bio' AS bio_text
FROM accounts ORDER BY id;
-- end::presence[]

-- tag::indexes[]
CREATE INDEX accounts_profile_gin ON accounts USING gin(profile);
CREATE INDEX accounts_skills_gin
    ON accounts USING gin((profile->'skills'));
CREATE INDEX accounts_bio_btree ON accounts((profile->>'bio'));
CREATE INDEX accounts_created ON accounts(created_at);
CREATE INDEX accounts_with_bio ON accounts(id)
    WHERE profile ? 'bio';
-- end::indexes[]

-- tag::queries[]
SELECT id FROM accounts WHERE profile @> '{"skills":["Go"]}';

SELECT id FROM accounts WHERE profile ? 'bio';

SELECT id FROM accounts WHERE (profile->'skills') ? 'Go';

SELECT id FROM accounts WHERE profile->>'bio' = 'Hi';

SELECT id FROM accounts
WHERE created_at >= '2026-01-02T00:00:00Z'::timestamptz;
-- end::queries[]

-- tag::path[]
SELECT id FROM accounts
WHERE profile @? '$.skills[*] ? (@ == "Go")';
-- end::path[]

-- tag::modify[]
UPDATE accounts
SET profile = jsonb_set(profile, '{bio}', '"New"'::jsonb),
    revision = revision + 1
WHERE id = 'user-a' AND revision = 0
RETURNING id, revision;

UPDATE accounts
SET profile = jsonb_set(profile, '{bio}', '"Stale"'::jsonb),
    revision = revision + 1
WHERE id = 'user-a' AND revision = 0
RETURNING id, revision;
-- end::modify[]

-- tag::count[]
SELECT skill, count(*) AS accounts
FROM accounts
CROSS JOIN LATERAL jsonb_array_elements_text(profile->'skills')
    AS skill
GROUP BY skill ORDER BY accounts DESC, skill;
-- end::count[]

-- tag::arrays[]
UPDATE accounts
SET profile = jsonb_set(profile, '{skills}',
        coalesce(profile->'skills', '[]') || '["Rust"]'),
    revision = revision + 1
WHERE id = 'user-a' AND revision = 1
  AND NOT coalesce(profile->'skills', '[]') ? 'Rust'
RETURNING revision, profile->'skills' AS skills;

UPDATE accounts
SET profile = jsonb_set(profile, '{skills}',
        (profile->'skills') - 'Rust'),
    revision = revision + 1
WHERE id = 'user-a' AND revision = 2 AND profile ? 'skills'
RETURNING revision, profile->'skills' AS skills;
-- end::arrays[]

-- tag::operators[]
SELECT jsonb_set('{"profile":{}}', '{profile,bio}', 'null', true);

SELECT jsonb_set('{}', '{profile,bio}', 'null', true);

SELECT '{"profile":{"bio":"Hi","skills":["Go"]}}'::jsonb
       || '{"profile":{"bio":null}}'::jsonb;

SELECT '{"bio":null,"skills":["Go"]}'::jsonb - 'bio';
-- end::operators[]

-- tag::explain[]
ANALYZE accounts;
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM accounts WHERE profile @> '{"skills":["Go"]}';
-- end::explain[]

-- tag::force[]
SET LOCAL enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT id FROM accounts WHERE profile @> '{"skills":["Go"]}';
SET LOCAL enable_seqscan = on;
-- end::force[]

-- tag::many[]
CREATE TEMP TABLE many ON COMMIT DROP AS
SELECT n AS id, CASE WHEN n % 1000 = 0
    THEN '{"skills":["COBOL"]}'::jsonb
    ELSE '{"skills":["Go"]}' END AS profile
FROM generate_series(1, 20000) AS n;

CREATE INDEX many_profile ON many
    USING gin(profile jsonb_path_ops);

ANALYZE many;

EXPLAIN (COSTS OFF)
SELECT id FROM many WHERE profile @> '{"skills":["COBOL"]}';

EXPLAIN (COSTS OFF)
SELECT id FROM many WHERE profile @> '{"skills":["Go"]}';
-- end::many[]

-- tag::legacy[]
CREATE TEMP TABLE legacy (id text PRIMARY KEY, profile json NOT NULL)
    ON COMMIT DROP;
INSERT INTO legacy VALUES ('user-a', '{"bio":null}'),
    ('user-b', '{"skills":["Python"]}'), ('user-c', '{"bio":"Hi"}');
-- end::legacy[]
-- tag::expand[]
ALTER TABLE legacy ADD COLUMN profile_new jsonb;
CREATE FUNCTION pg_temp.copy_profile() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.profile_new := NEW.profile::jsonb;
    RETURN NEW;
END $$;
CREATE TRIGGER copy_profile BEFORE INSERT OR UPDATE ON legacy
FOR EACH ROW EXECUTE FUNCTION pg_temp.copy_profile();
-- end::expand[]
-- tag::backfill[]
WITH batch AS (
    SELECT id FROM legacy WHERE profile_new IS NULL
    ORDER BY id LIMIT 2 FOR UPDATE SKIP LOCKED)
UPDATE legacy SET profile = profile
FROM batch WHERE legacy.id = batch.id;
-- end::backfill[]
UPDATE legacy SET profile = '{"bio":"Newer"}' WHERE id = 'user-c';
WITH batch AS (
    SELECT id FROM legacy WHERE profile_new IS NULL
    ORDER BY id LIMIT 2 FOR UPDATE SKIP LOCKED)
UPDATE legacy SET profile = profile
FROM batch WHERE legacy.id = batch.id;
-- tag::compare[]
SELECT count(*) FILTER (WHERE profile_new IS NULL) AS waiting,
       count(*) FILTER (WHERE profile_new <> profile::jsonb)
           AS different
FROM legacy;
-- end::compare[]
SELECT profile_new FROM legacy WHERE id = 'user-c';

-- Assertions; none imply plan selection on another dataset.
DO $$
BEGIN
    IF ('{"bio":null,"bio":"Hi"}'::jsonb->>'bio')
        IS DISTINCT FROM 'Hi' THEN
        RAISE EXCEPTION 'last duplicate name not retained';
    END IF;
    IF (SELECT array_agg(id ORDER BY id) FROM accounts
        WHERE profile @> '{"skills":["Go"]}')
        IS DISTINCT FROM ARRAY['user-a','user-c']::text[] THEN
        RAISE EXCEPTION 'containment mismatch';
    END IF;
    IF (SELECT array_agg(id ORDER BY id) FROM accounts
        WHERE (profile->'skills') ? 'Go')
        IS DISTINCT FROM ARRAY['user-a','user-c']::text[] THEN
        RAISE EXCEPTION 'expression predicate mismatch';
    END IF;
    IF (SELECT array_agg(id ORDER BY id) FROM accounts
        WHERE profile @? '$.skills[*] ? (@ == "Go")')
        IS DISTINCT FROM ARRAY['user-a','user-c']::text[] THEN
        RAISE EXCEPTION 'path mismatch';
    END IF;
    IF (SELECT profile->>'bio' FROM accounts WHERE id='user-a')
        IS DISTINCT FROM 'New' OR
        (SELECT revision FROM accounts WHERE id='user-a')
        IS DISTINCT FROM 3 THEN
        RAISE EXCEPTION 'stale writer not excluded';
    END IF;
    IF jsonb_set('{}', '{profile,bio}', 'null', true)
        IS DISTINCT FROM '{}'::jsonb THEN
        RAISE EXCEPTION 'missing parent should remain absent';
    END IF;
    BEGIN
        INSERT INTO accounts(id, username, created_at, profile)
        VALUES ('user-d', 'dave', now(), '{"bio":3}');
        RAISE EXCEPTION 'invalid profile accepted';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;
END;
$$;
ROLLBACK;
