"""Work kept on a phone and sent when the internet comes back. However often it arrives, it counts once."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest
from conftest import ADULT, KID, KID_RECORD, PARENT

SEND = "SELECT app.save_once(%s, %s, %s)"
DAY = 86400


def send(con, work, body="My name is Aisha.", age=0):
    return con.execute(SEND, [work, body, age]).fetchone()[0]


def saved(school, body="My name is Aisha."):
    return school.truth("SELECT COUNT(*) FROM app.writing WHERE body = %s", body)[0][0]


def libyan_day(school, seconds_ago):
    return school.truth("SELECT ((NOW() - %s * INTERVAL '1 second') AT TIME ZONE 'Africa/Tripoli')::DATE::TEXT", seconds_ago)[0][0]


def test_the_same_work_again_changes_nothing(school):
    phone, work = school.as_(KID), uuid.uuid4()
    first, second = send(phone, work), send(phone, work)
    assert (first.pop("again"), second.pop("again")) == (False, True)
    assert first == second and saved(school) == 1


def test_writing_the_same_words_again_on_purpose_is_new_work(school):
    phone = school.as_(KID)
    send(phone, uuid.uuid4()), send(phone, uuid.uuid4())
    assert saved(school) == 2


def test_eight_tabs_send_it_at_the_same_moment(school):
    work, tabs, together = uuid.uuid4(), [school.as_(KID) for _ in range(8)], Barrier(8)

    def press(tab):
        together.wait()
        return send(tab, work)["again"]
    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(press, tabs)) == [False] + [True] * 7
    assert saved(school) == 1


def test_refused_work_leaves_no_receipt(school):
    phone, work = school.as_(KID), uuid.uuid4()
    with pytest.raises(psycopg.errors.CheckViolation):
        send(phone, work, body="")
    assert send(phone, work)["again"] is False


def test_another_student_cannot_collect_someone_elses_receipt(school):
    work = uuid.uuid4()
    send(school.as_(KID), work)
    assert send(school.as_(ADULT), work, body="My name is Omar.")["again"] is False


def test_a_parent_cannot_hand_in_work(school):
    with pytest.raises(psycopg.errors.RaiseException, match="No student record"):
        send(school.as_(PARENT), uuid.uuid4())


@pytest.mark.parametrize("age, counted", [(0, 0), (2 * DAY, 2 * DAY), (40 * DAY, 0), (-5 * DAY, 0)],
                         ids=["now", "two days late", "too late", "a clock set in the future"])
def test_the_day_it_counts_for(school, age, counted):
    assert send(school.as_(KID), uuid.uuid4(), age=age)["written_on"] == libyan_day(school, counted)
