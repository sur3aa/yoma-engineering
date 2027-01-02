"""Take one protection out of the schema at a time, or add one mistake. The other tests have to notice."""
import psycopg
import pytest
import test_access as access
import test_save_once as save
from conftest import ADULT_RECORD, DAY, KID, KID_RECORD, PARENT, SCHEMA, STRANGER, build, drop


def without(old, new=""):
    assert SCHEMA.count(old) == 1, f"the schema no longer has: {old}"
    return SCHEMA.replace(old, new)


REMOVED = {
    "row-level security on writing": (
        "ALTER TABLE app.writing ENABLE ROW LEVEL SECURITY;", "",
        lambda s: access.test_each_person_sees_only_their_own_students(s, STRANGER, [])),
    "COALESCE around a NULL": (
        "COALESCE(student = private.my_student_id() AND is_adult, FALSE)", "(student = private.my_student_id() AND is_adult)",
        lambda s: access.test_who_may_not_give_consent(s, PARENT, ADULT_RECORD)),
    "the age check on consent": (
        " AND is_adult, FALSE)", ", FALSE)",
        lambda s: access.test_who_may_not_give_consent(s, KID, KID_RECORD)),
    "checking the account is active": (
        " AND role = wanted AND is_active)", " AND role = wanted)",
        lambda s: access.test_an_account_that_is_switched_off_sees_nothing(s, PARENT)),
    "functions starting closed": (
        "ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;", "",
        access.test_a_visitor_can_call_no_function),
    "whose receipt it is": (
        "WHERE r.student_id = student AND r.work_id = work", "WHERE r.work_id = work",
        save.test_another_student_cannot_collect_someone_elses_receipt),
    "one at a time for each student": (
        "PERFORM pg_advisory_xact_lock(hashtextextended(student::TEXT, 0));", "PERFORM pg_sleep(0);",
        save.test_a_second_tab_waits_for_the_first_and_gets_its_answer),
    "families kept out of the students table": (
        "USING (private.has_role('admin') OR private.is_my_pupil(id));",
        "USING (private.has_role('admin') OR private.is_my_pupil(id) OR private.is_my_child(id));",
        access.test_families_never_see_the_staff_note),
    "archived students being gone": (
        " AND s.archived_at IS NULL);", ");",
        access.test_an_archived_student_is_gone_for_everyone_but_the_admin),
    "days being Libyan days": (
        "AT TIME ZONE 'Africa/Tripoli'", "AT TIME ZONE 'UTC'",
        save.test_work_done_just_after_midnight_in_libya),
    "late work having a limit of a week": (
        "age > 7 * 86400", "age > 30 * 86400",
        lambda s: save.test_the_day_it_counts_for(s, 8 * DAY, 0)),
    "noticing other words under the same id": (
        "IF known IS DISTINCT FROM print THEN", "IF FALSE THEN",
        save.test_different_words_under_the_same_id_are_never_called_saved),
    "a clock set in the future": (
        "GREATEST(0, COALESCE(age_seconds, 0))", "COALESCE(age_seconds, 0)",
        lambda s: save.test_the_day_it_counts_for(s, -5 * DAY, 0)),
}

# Mistakes that are easy to make later, when the schema grows.
ADDED = {
    "a view, which ignores row-level security": (
        "CREATE VIEW app.class_list AS SELECT * FROM app.students; GRANT SELECT ON app.class_list TO signed_in;",
        access.test_everything_that_can_be_read_follows_row_level_security),
    "a materialized view, which can't have it": (
        "CREATE MATERIALIZED VIEW app.class_list AS SELECT * FROM app.students; GRANT SELECT ON app.class_list TO signed_in;",
        access.test_everything_that_can_be_read_follows_row_level_security),
    "a partitioned table without it": (
        "CREATE TABLE app.visits (student_id UUID, day DATE) PARTITION BY RANGE (day);",
        access.test_everything_that_can_be_read_follows_row_level_security),
    "a function that looks in a schema, not at full names": (
        "CREATE FUNCTION app.how_many() RETURNS BIGINT LANGUAGE sql SECURITY DEFINER SET search_path = app AS 'SELECT COUNT(*) FROM students';",
        access.test_functions_with_extra_rights_have_an_empty_search_path),
    "a function made by another role, which starts open": (
        """DO $$ BEGIN CREATE ROLE other_maker NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
           GRANT USAGE, CREATE ON SCHEMA app TO other_maker; SET ROLE other_maker;
           CREATE FUNCTION app.theirs() RETURNS INT LANGUAGE sql AS 'SELECT 1'; RESET ROLE;""",
        access.test_a_visitor_can_call_no_function),
}


# The ways a check can fail. Anything else, such as a typo in the damaged schema, is a real error.
NOTICED = (AssertionError, pytest.fail.Exception, psycopg.errors.UniqueViolation)


@pytest.mark.parametrize("protection", REMOVED)
def test_removing_it_is_noticed(protection):
    old, new, check = REMOVED[protection]
    notices(check, without(old, new))


@pytest.mark.parametrize("mistake", ADDED)
def test_adding_it_is_noticed(mistake):
    sql, check = ADDED[mistake]
    notices(check, SCHEMA + sql)


def notices(check, schema):
    name, school = build(schema)
    try:
        with pytest.raises(NOTICED):
            check(school)
    finally:
        drop(name, school)
