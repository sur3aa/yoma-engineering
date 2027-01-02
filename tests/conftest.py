import os
import uuid
from pathlib import Path

import psycopg
import pytest

SCHEMA = (Path(__file__).parent.parent / "lab" / "schema.sql").read_text(encoding="utf-8")
SERVER = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")


def fixed(n):
    return uuid.UUID(int=n)


ADMIN, TUTOR, OTHER_TUTOR, PARENT, OTHER_PARENT, KID, ADULT, STRANGER = (fixed(n) for n in range(1, 9))
KID_RECORD, ADULT_RECORD = fixed(101), fixed(102)
DAY = 86400


class School:
    """One throwaway database, and a connection for each person who might try something."""

    def __init__(self, url):
        self.url, self.open = url, []
        self.owner = self.connect()

    def connect(self):
        con = psycopg.connect(self.url, autocommit=True)
        self.open.append(con)
        return con

    def as_(self, account, role="signed_in"):
        con = self.connect()
        con.execute("SELECT set_config('request.account', %s, FALSE)", [str(account or "")])
        con.execute(f"SET ROLE {role}")
        return con

    def visitor(self):
        return self.as_(None, "visitor")

    def truth(self, sql, *values):
        """What is really in the database, seen by its owner. Never used to test access."""
        return self.owner.execute(sql, values).fetchall()

    def close(self):
        for con in self.open:
            con.close()


def build(schema):
    name = f"school_{uuid.uuid4().hex}"
    with psycopg.connect(SERVER, autocommit=True) as con:
        con.execute(f"CREATE DATABASE {name}")
    school = School(psycopg.conninfo.make_conninfo(SERVER, dbname=name))
    school.owner.execute(schema)
    people = [(ADMIN, "admin"), (TUTOR, "tutor"), (OTHER_TUTOR, "tutor"), (PARENT, "parent"),
              (OTHER_PARENT, "parent"), (KID, "student"), (ADULT, "student")]
    with school.owner.cursor() as cur:
        cur.executemany("INSERT INTO app.accounts (id, role) VALUES (%s, %s)", people)
        cur.executemany(
            "INSERT INTO app.students (id, account_id, tutor_account, first_name, born, staff_note) VALUES (%s, %s, %s, %s, %s, 'staff only')",
            [(KID_RECORD, KID, TUTOR, "Aisha", "2018-01-01"), (ADULT_RECORD, ADULT, OTHER_TUTOR, "Omar", "1990-01-01")])
        cur.executemany("INSERT INTO app.guardians VALUES (%s, %s)", [(KID_RECORD, PARENT), (ADULT_RECORD, OTHER_PARENT)])
        cur.executemany("INSERT INTO app.writing (student_id, body, written_on) VALUES (%s, %s, CURRENT_DATE)",
                        [(KID_RECORD, "by Aisha"), (ADULT_RECORD, "by Omar")])
    return name, school


def drop(name, school):
    school.close()
    with psycopg.connect(SERVER, autocommit=True) as con:
        con.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def school():
    name, school = build(SCHEMA)
    yield school
    drop(name, school)
