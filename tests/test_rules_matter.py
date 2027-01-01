"""Take one protection out of the schema at a time. The other tests have to notice."""
import psycopg
import pytest
import test_access as access
import test_save_once as save
from conftest import ADULT_RECORD, KID, KID_RECORD, PARENT, SCHEMA, STRANGER, build, drop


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
}


# The ways a check can fail. Anything else, such as a typo in the damaged schema, is a real error.
NOTICED = (AssertionError, pytest.fail.Exception, psycopg.errors.UniqueViolation)


@pytest.mark.parametrize("protection", REMOVED)
def test_removing_it_is_noticed(protection):
    old, new, check = REMOVED[protection]
    name, school = build(without(old, new))
    try:
        with pytest.raises(NOTICED):
            check(school)
    finally:
        drop(name, school)
