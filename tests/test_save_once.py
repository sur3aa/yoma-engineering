"""Work kept on a phone and sent when the internet comes back. However often it arrives, it counts once."""
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import psycopg
import pytest
from conftest import ADULT, DAY, KID, PARENT

SEND = "SELECT app.save_once(%s, %s, %s)"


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


def test_different_words_under_the_same_id_are_never_called_saved(school):
    """The first answer was lost, the student changed a line, and the phone sent it under the old id."""
    phone, work = school.as_(KID), uuid.uuid4()
    send(phone, work)
    with pytest.raises(psycopg.errors.RaiseException, match="already used"):
        send(phone, work, body="My name is Aisha. I am eight.")
    assert send(phone, work)["again"] is True                                          # the old words still have their receipt
    assert send(phone, uuid.uuid4(), body="My name is Aisha. I am eight.")["again"] is False


def test_eight_tabs_send_it_at_the_same_moment(school):
    work, tabs, together = uuid.uuid4(), [school.as_(KID) for _ in range(8)], Barrier(8)

    def press(tab):
        together.wait()
        return send(tab, work)["again"]
    with ThreadPoolExecutor(8) as pool:
        assert sorted(pool.map(press, tabs)) == [False] + [True] * 7
    assert saved(school) == 1


def test_a_second_tab_waits_for_the_first_and_gets_its_answer(school):
    """The same race without luck: the first tab isn't finished until the second is stuck behind it."""
    work, first, second = uuid.uuid4(), school.as_(KID), school.as_(KID)
    with ThreadPoolExecutor(1) as pool:
        with first.transaction():
            assert send(first, work)["again"] is False
            waiting = pool.submit(send, second, work)
            give_up = time.monotonic() + 10
            while school.truth("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", second.info.backend_pid) != [("Lock",)]:
                assert not waiting.done() and time.monotonic() < give_up, "the second tab never had to wait"
                time.sleep(0.01)
        assert waiting.result(timeout=10)["again"] is True
    assert saved(school) == 1


def test_refused_work_leaves_no_receipt(school):
    phone, work = school.as_(KID), uuid.uuid4()
    with pytest.raises(psycopg.errors.CheckViolation):
        send(phone, work, body="")
    assert send(phone, work)["again"] is False


def test_another_student_cannot_collect_someone_elses_receipt(school):
    work = uuid.uuid4()
    send(school.as_(KID), work)
    assert send(school.as_(ADULT), work)["again"] is False      # the same words, so only the student differs
    assert saved(school) == 2


def test_a_parent_cannot_hand_in_work(school):
    with pytest.raises(psycopg.errors.RaiseException, match="No student record"):
        send(school.as_(PARENT), uuid.uuid4())


@pytest.mark.parametrize("age, counted", [(0, 0), (2 * DAY, 2 * DAY), (6 * DAY, 6 * DAY), (8 * DAY, 0), (-5 * DAY, 0)],
                         ids=["now", "two days late", "six days late", "too late", "a clock set in the future"])
def test_the_day_it_counts_for(school, age, counted):
    assert send(school.as_(KID), uuid.uuid4(), age=age)["written_on"] == libyan_day(school, counted)


def test_work_done_just_after_midnight_in_libya(school):
    """11 pm in UTC is 1 am the next day in Libya. Libya and UTC share a date for 22 hours out of 24, so a
    test that only uses "now" would pass with the wrong time zone unless it ran late in the evening."""
    age, day = school.truth("""
        WITH last AS (SELECT MAX(t) AS at FROM generate_series(date_trunc('day', NOW(), 'UTC') - INTERVAL '1 hour', NOW(), '1 day') AS t)
        SELECT EXTRACT(EPOCH FROM NOW() - at)::INT, ((at AT TIME ZONE 'UTC')::DATE + 1)::TEXT FROM last""")[0]
    assert send(school.as_(KID), uuid.uuid4(), age=age)["written_on"] == day
