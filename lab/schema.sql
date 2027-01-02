-- A small school with Yoma's access rules, cut down until it fits in one file.
-- Every person and message in it is invented.

CREATE SCHEMA app;       -- what the website may use
CREATE SCHEMA private;   -- helpers no visitor can call directly

DO $$ BEGIN
  CREATE ROLE visitor NOLOGIN;      -- not signed in
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
  CREATE ROLE signed_in NOLOGIN;    -- signed in; the database works out who
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

GRANT USAGE ON SCHEMA app TO visitor, signed_in;
GRANT USAGE ON SCHEMA private TO signed_in;

-- New functions start closed. Postgres opens them to everyone unless told otherwise. This covers only
-- functions made by the role that runs this line, so a test looks at all of them.
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

-- People -------------------------------------------------------------------------------------------

CREATE TABLE app.accounts (
  id UUID PRIMARY KEY,
  role TEXT NOT NULL CHECK (role IN ('admin', 'tutor', 'parent', 'student')),
  is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE app.students (
  id UUID PRIMARY KEY,
  account_id UUID UNIQUE REFERENCES app.accounts (id),
  tutor_account UUID REFERENCES app.accounts (id),
  first_name TEXT NOT NULL,
  born DATE NOT NULL,
  staff_note TEXT,               -- families must never see this
  archived_at TIMESTAMPTZ
);

CREATE TABLE app.guardians (
  student_id UUID NOT NULL REFERENCES app.students (id),
  account_id UUID NOT NULL REFERENCES app.accounts (id),
  PRIMARY KEY (student_id, account_id)
);

CREATE TABLE app.writing (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  student_id UUID NOT NULL REFERENCES app.students (id),
  body TEXT NOT NULL CHECK (char_length(body) BETWEEN 1 AND 5000),
  written_on DATE NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- A receipt for each piece of work, under the id the student's phone gave it.
CREATE TABLE app.receipts (
  student_id UUID NOT NULL REFERENCES app.students (id),
  work_id UUID NOT NULL,
  fingerprint BYTEA NOT NULL,    -- of the words, so that other words under the same id are noticed
  answer JSONB NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (student_id, work_id)
);

CREATE TABLE app.recording_consent (
  student_id UUID PRIMARY KEY REFERENCES app.students (id),
  given_by UUID NOT NULL REFERENCES app.accounts (id),
  given_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Who is asking? -----------------------------------------------------------------------------------
-- SECURITY DEFINER lets these read tables the caller can't. The empty search_path makes every name be
-- written in full, so a caller can't put their own "students" table in front of the real one.

CREATE FUNCTION private.me() RETURNS UUID LANGUAGE sql STABLE SET search_path = '' AS $$
  SELECT NULLIF(current_setting('request.account', TRUE), '')::UUID;
$$;

CREATE FUNCTION private.has_role(wanted TEXT) RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT EXISTS (SELECT 1 FROM app.accounts WHERE id = private.me() AND role = wanted AND is_active);
$$;

CREATE FUNCTION private.my_student_id() RETURNS UUID LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT id FROM app.students
  WHERE account_id = private.me() AND archived_at IS NULL AND private.has_role('student');
$$;

CREATE FUNCTION private.is_my_child(student UUID) RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT private.has_role('parent') AND EXISTS (
    SELECT 1 FROM app.guardians g JOIN app.students s ON s.id = g.student_id
    WHERE g.student_id = student AND g.account_id = private.me() AND s.archived_at IS NULL);
$$;

CREATE FUNCTION private.is_my_pupil(student UUID) RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT private.has_role('tutor') AND EXISTS (
    SELECT 1 FROM app.students WHERE id = student AND tutor_account = private.me() AND archived_at IS NULL);
$$;

-- Row-level security -------------------------------------------------------------------------------

ALTER TABLE app.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.students ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.guardians ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.writing ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.receipts ENABLE ROW LEVEL SECURITY;            -- no policy: only save_once() uses it
ALTER TABLE app.recording_consent ENABLE ROW LEVEL SECURITY;   -- no policy: only set_consent() uses it

GRANT SELECT ON app.students, app.writing TO signed_in;

-- Rows are all or nothing, so a family allowed to read this row would see staff_note too.
-- They use my_family() instead, which chooses the columns.
CREATE POLICY staff_read ON app.students FOR SELECT TO signed_in
  USING (private.has_role('admin') OR private.is_my_pupil(id));

CREATE POLICY read_writing ON app.writing FOR SELECT TO signed_in
  USING (private.has_role('admin') OR private.is_my_pupil(student_id)
         OR private.is_my_child(student_id) OR student_id = private.my_student_id());

CREATE FUNCTION app.my_family() RETURNS TABLE (student_id UUID, first_name TEXT)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT id, students.first_name FROM app.students
  WHERE id = private.my_student_id() OR private.is_my_child(id);
$$;

-- Consent to record a child's voice ----------------------------------------------------------------

CREATE FUNCTION app.set_consent(student UUID, allowed BOOLEAN) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
  is_adult BOOLEAN := (SELECT born <= CURRENT_DATE - INTERVAL '18 years' FROM app.students WHERE id = student);
BEGIN
  -- For anyone who isn't a student, my_student_id() is NULL, so "student = NULL" is NULL too. NOT NULL
  -- is still NULL, and IF NULL doesn't run. Without COALESCE, any parent could give an adult student's consent.
  -- A child's stays safe by luck: NULL AND FALSE is FALSE. That is why it's easy to miss in a test.
  IF NOT (private.has_role('admin') OR private.is_my_child(student)
          OR COALESCE(student = private.my_student_id() AND is_adult, FALSE)) THEN
    RAISE EXCEPTION 'A parent needs to give this permission.';
  END IF;
  IF allowed THEN
    INSERT INTO app.recording_consent (student_id, given_by) VALUES (student, private.me())
    ON CONFLICT (student_id) DO NOTHING;
  ELSE
    DELETE FROM app.recording_consent WHERE student_id = student;
  END IF;
END;
$$;

-- Work sent late, perhaps twice --------------------------------------------------------------------
-- The phone gives each piece of work an id and keeps sending it until it gets an answer. The answer
-- can be lost after the work arrived, so the same work comes again and must not count again.

CREATE FUNCTION app.save_once(work UUID, body TEXT, age_seconds INTEGER DEFAULT 0) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
  student UUID := private.my_student_id();
  age INTEGER := GREATEST(0, COALESCE(age_seconds, 0));
  done_on DATE;
  print BYTEA := sha256(convert_to(save_once.body, 'UTF8'));
  known BYTEA;
  answer JSONB;
BEGIN
  IF student IS NULL THEN
    RAISE EXCEPTION 'No student record for this account';
  END IF;

  -- One at a time for each student. Without this, two open tabs both look for the receipt and both
  -- find nothing. The primary key still stops a second copy, but that tab gets an error instead of
  -- an answer, and keeps sending.
  PERFORM pg_advisory_xact_lock(hashtextextended(student::TEXT, 0));

  SELECT r.answer, r.fingerprint INTO answer, known FROM app.receipts r WHERE r.student_id = student AND r.work_id = work;
  IF FOUND THEN
    -- Saying "saved" here would make the phone delete words that were never kept.
    IF known IS DISTINCT FROM print THEN
      RAISE EXCEPTION 'This id was already used for other work';
    END IF;
    RETURN answer || '{"again": true}';
  END IF;

  -- The phone sends how long ago the work was done, never the date, because phone clocks are often
  -- wrong. Up to a week late, it counts for the day it was done in Libya, not the day in UTC.
  IF age > 7 * 86400 THEN age := 0; END IF;
  done_on := ((NOW() - age * INTERVAL '1 second') AT TIME ZONE 'Africa/Tripoli')::DATE;

  INSERT INTO app.writing (student_id, body, written_on) VALUES (student, save_once.body, done_on);
  answer := jsonb_build_object('written_on', done_on);
  INSERT INTO app.receipts (student_id, work_id, fingerprint, answer) VALUES (student, work, print, answer);
  RETURN answer || '{"again": false}';
END;
$$;

GRANT EXECUTE ON FUNCTION private.me(), private.has_role(TEXT), private.my_student_id(),
  private.is_my_child(UUID), private.is_my_pupil(UUID),
  app.my_family(), app.set_consent(UUID, BOOLEAN), app.save_once(UUID, TEXT, INTEGER) TO signed_in;
