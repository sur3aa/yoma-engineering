"""Who can see and change what, asked as each person, with no website in the way."""
import psycopg
import pytest
from conftest import (ADMIN, ADULT, ADULT_RECORD, KID, KID_RECORD, OTHER_PARENT, OTHER_TUTOR, PARENT,
                      STRANGER, TUTOR)

EVERYONE = [ADMIN, TUTOR, OTHER_TUTOR, PARENT, OTHER_PARENT, KID, ADULT, STRANGER]


def bodies(con):
    return sorted(b for (b,) in con.execute("SELECT body FROM app.writing"))


@pytest.mark.parametrize("person, sees", [
    (ADMIN, ["by Aisha", "by Omar"]),
    (TUTOR, ["by Aisha"]), (PARENT, ["by Aisha"]), (KID, ["by Aisha"]),
    (OTHER_TUTOR, ["by Omar"]), (OTHER_PARENT, ["by Omar"]), (ADULT, ["by Omar"]),
    (STRANGER, []),
], ids=["admin", "tutor", "parent", "kid", "other tutor", "other parent", "adult", "stranger"])
def test_each_person_sees_only_their_own_students(school, person, sees):
    assert bodies(school.as_(person)) == sees


def test_a_visitor_can_read_no_table(school):
    for (table,) in school.truth("SELECT tablename FROM pg_tables WHERE schemaname = 'app'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            school.visitor().execute(f"SELECT * FROM app.{table}")


def test_a_visitor_can_call_no_function(school):
    assert school.truth("""SELECT proname FROM pg_proc WHERE pronamespace IN ('app'::regnamespace, 'private'::regnamespace)
                           AND has_function_privilege('visitor', oid, 'execute')""") == []


def test_everything_that_can_be_read_follows_row_level_security(school):
    """A view reads its tables as the person who made it, unless it says security_invoker. A materialized view
    is a copy and can't have rules at all, so none may be where the website can reach it."""
    assert school.truth("""SELECT relname FROM pg_class WHERE relnamespace = 'app'::regnamespace
                           AND CASE WHEN relkind IN ('r', 'p') THEN NOT relrowsecurity
                                    WHEN relkind = 'v' THEN NOT COALESCE(reloptions, '{}') && '{security_invoker=true,security_invoker=on,security_invoker=1}'
                                    ELSE relkind IN ('m', 'f') END""") == []


def test_functions_with_extra_rights_have_an_empty_search_path(school):
    """A path such as "app" isn't enough. Postgres looks for a temporary table first, and anyone may make one."""
    assert school.truth("""SELECT proname FROM pg_proc WHERE pronamespace IN ('app'::regnamespace, 'private'::regnamespace)
                           AND prosecdef AND NOT COALESCE(proconfig, '{}') @> ARRAY['search_path=""']""") == []


def test_a_function_added_later_starts_closed(school):
    school.owner.execute("CREATE FUNCTION app.added_later() RETURNS INT LANGUAGE sql AS 'SELECT 1'")
    for con in (school.visitor(), school.as_(ADMIN)):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            con.execute("SELECT app.added_later()")


def test_nobody_writes_to_a_table_directly(school):
    for person in EVERYONE:
        for change in ("INSERT INTO app.guardians VALUES (%s, %s)", "UPDATE app.students SET tutor_account = %s WHERE id <> %s",
                       "DELETE FROM app.writing WHERE student_id IN (%s, %s)"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                school.as_(person).execute(change, [ADULT_RECORD, person])


def test_families_never_see_the_staff_note(school):
    for person in (PARENT, KID):
        con = school.as_(person)
        assert con.execute("SELECT staff_note FROM app.students").fetchall() == []
        family = con.execute("SELECT * FROM app.my_family()")
        assert [c.name for c in family.description] == ["student_id", "first_name"]
        assert family.fetchall() == [(KID_RECORD, "Aisha")]


@pytest.mark.parametrize("person", [TUTOR, PARENT, KID], ids=["tutor", "parent", "kid"])
def test_an_account_that_is_switched_off_sees_nothing(school, person):
    con = school.as_(person)
    assert bodies(con) == ["by Aisha"]
    school.owner.execute("UPDATE app.accounts SET is_active = FALSE WHERE id = %s", [person])
    assert bodies(con) == []            # the same session, with no new sign-in


def test_an_archived_student_is_gone_for_everyone_but_the_admin(school):
    school.owner.execute("UPDATE app.students SET archived_at = NOW() WHERE id = %s", [KID_RECORD])
    for person in (TUTOR, PARENT, KID):
        assert bodies(school.as_(person)) == []
    assert "by Aisha" in bodies(school.as_(ADMIN))


@pytest.mark.parametrize("person, student", [(PARENT, KID_RECORD), (ADULT, ADULT_RECORD), (ADMIN, KID_RECORD)],
                         ids=["parent for a child", "adult for themself", "admin"])
def test_who_may_give_consent(school, person, student):
    school.as_(person).execute("SELECT app.set_consent(%s, TRUE)", [student])
    assert school.truth("SELECT student_id, given_by FROM app.recording_consent") == [(student, person)]


@pytest.mark.parametrize("person, student", [
    (KID, KID_RECORD), (OTHER_PARENT, KID_RECORD), (TUTOR, KID_RECORD), (ADULT, KID_RECORD), (STRANGER, KID_RECORD),
    (KID, ADULT_RECORD), (PARENT, ADULT_RECORD), (OTHER_TUTOR, ADULT_RECORD), (STRANGER, ADULT_RECORD),
], ids=["child for themself", "another parent", "their tutor", "another student", "a stranger",
        "a child for an adult", "another adult's parent", "the adult's tutor", "a stranger for an adult"])
def test_who_may_not_give_consent(school, person, student):
    with pytest.raises(psycopg.errors.RaiseException, match="A parent needs to give this permission"):
        school.as_(person).execute("SELECT app.set_consent(%s, TRUE)", [student])
    assert school.truth("SELECT * FROM app.recording_consent") == []
