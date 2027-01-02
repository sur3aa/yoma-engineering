[![The Yoma home page: Learn English in Libya, over the Red Castle in Tripoli at night](img/yoma.jpg)](https://yomaenglish.com)

[![tests](https://github.com/sur3aa/yoma-engineering/actions/workflows/tests.yml/badge.svg)](https://github.com/sur3aa/yoma-engineering/actions/workflows/tests.yml)

# How Yoma English is built

[Yoma English](https://yomaenglish.com) is an English school for kids, teens and adults in Libya. I built the platform behind it: the lessons, the student, parent and tutor portals, class booking, placement tests, and the staff pages, in English and Arabic.

The code is private because it runs a real school and holds children's details. This repository explains the decisions, and [`lab/`](lab/schema.sql) has the two hardest parts cut down until they fit in one file, so you can run them and try to break them.

| | |
| --- | --- |
| **Site and server** | Next.js and TypeScript on Vercel, in Dublin |
| **Database** | Postgres 17 on Supabase, in Ireland |
| **Started** | 3 November 2026 |
| **Size** | About 86,000 lines of TypeScript, 68 database migrations |
| **Tests** | 215 files, including a real Postgres, a real Chrome, and attacks over HTTP |

## Two problems that shaped it

### The internet goes off in the middle of a lesson

Power cuts and dropped connections are normal in Libya. A child finishes a lesson, presses send, and the connection dies. Did it arrive? The phone can't know.

If it doesn't send again, the work is lost. If it does, the teacher may get it twice and the scores count double. So each piece of work gets an id on the phone, and the server keeps a receipt for it. Sending again returns the first answer and changes nothing.

Then the details start. Two open tabs can send at the same moment. Phone clocks are often wrong, so the phone sends *how long ago* the work was done, never the date. And work sent after a power cut should still count for the day the child did it, in Libya's time.

[Read more](docs/weak-internet.md) · [The function](lab/schema.sql) · [Eight tabs pressing send together](tests/test_save_once.py)

### One family must never see another's child

Checking that in the website means every page has to get it right, every time. So the database decides. Each request reaches Postgres as a particular person, and row-level security works out which rows exist for them. If a page has a bug, the rows still aren't there.

Two things are easy to miss. Row-level security hides rows, not columns, so a parent who may read their child's record would also see the private staff notes on it. And a check involving `NULL` can quietly let someone through.

[Read more](docs/who-can-see-what.md) · [The rules](lab/schema.sql) · [Every person trying everything](tests/test_access.py)

## Run it

You need Python and any empty Postgres 15 or later. With Docker:

```console
$ docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:17
$ pip install -r requirements.txt
$ pytest
63 passed
```

In 18 of those tests the schema is broken on purpose. Thirteen take out one protection, such as the lock, the age check or the `COALESCE`. Five add a mistake that's easy to make later, such as a view that ignores the access rules. Each time, another test has to notice. A security test that can't fail isn't worth much, and [some of mine couldn't](docs/tests-that-could-not-fail.md).

## Also worth reading

- [Decisions, and what I turned down](docs/decisions.md)
- [What went wrong](docs/what-went-wrong.md)
- [Tests that could not fail](docs/tests-that-could-not-fail.md)

The lab is a teaching copy, not the live schema. Every name in it is invented.

MIT licence.
