# Decisions, and what I turned down

**The browser never talks to the database service** (25 November 2026)
Everything goes through Yoma's own server, so the session can live in a cookie that scripts can't read. *Turned down:* calling Supabase from the browser, which is simpler and saves a hop, but leaves the session where an injected script can reach it.

**No class leaderboards** (27 November)
They might make children practise more. But I couldn't make one fair and private for under-11s without opt-in, nicknames and hidden ranks, so there isn't one. Streaks count a student's own days only.

**Skipping is allowed, but the ending is honest** (12 December)
Some students are shy and some phones have no microphone, so a lesson can be finished without the speaking part. The last screen then says "Nearly there!", with a button to do the speaking now. *Turned down:* a hard lock, and the old version, which said "Amazing work!" to a student who had skipped everything.

**New activities are never inserted in the middle of a lesson** (12 December)
Saved answers are stored by activity number. Adding one in the middle would attach every later answer to the wrong question. New ones go at the end.

**A student chooses to send a recording** (8 December)
Recordings are private until the student sends one to the teacher, and a parent can withdraw permission at any time. The old text promised that teachers heard every recording. They didn't, so either the text or the behaviour had to change.

**Applied migrations are never edited**
Every change to the database is a new file, even a one-line fix. A backup is taken and a restore tested before each release.
