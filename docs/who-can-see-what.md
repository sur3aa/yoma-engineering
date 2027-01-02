# Who can see what

There are four kinds of account: admin, tutor, parent and student. Nobody can sign up alone.

A request passes three checks, and only the last one is trusted to be enough:

```mermaid
flowchart LR
    B[Browser] --> P["Proxy: is this your area?"]
    P --> L["Server: check the role again"]
    L --> D["Postgres: which rows exist for you?"]
```

The browser never talks to the database service. It asks Yoma's own server, and the session is in a cookie that scripts on the page can't read. So a script injected into a page can't steal a session. It costs one extra hop on every request, which I think is a fair price for a school.

## Things that are easy to get wrong

**`NULL` can open a door.** This check looks right:

```sql
IF NOT (is_admin() OR is_my_child(student) OR (student = my_student_id() AND is_adult)) THEN
  RAISE EXCEPTION 'A parent needs to give this permission.';
END IF;
```

A parent has no student record, so `my_student_id()` is `NULL`. For an adult student, the whole bracket becomes `NULL`, `NOT NULL` is still `NULL`, and `IF NULL` doesn't run. Any parent could give an adult's consent.

With a *child's* record, `is_adult` is false, and `NULL AND FALSE` is `FALSE`, so the check works. Test it with a child only and you'd never know. The first version of the test in this repository made exactly that mistake. The fix is `COALESCE(..., FALSE)`.

**Row-level security hides rows, not columns.** Staff write private notes on a student's record. If a parent may read the row, they may read the note. So families have no access to the table at all. They call `my_family()`, which chooses the columns.

**New functions are open to everyone.** Postgres lets any role run a new function unless you change the default. One line at the top of the schema closes that, and a test adds a function and checks nobody can call it. The line only covers functions made by the role that ran it. If another role makes one, it starts open again, so a second test looks at every function there is.

**Switching off an account has to work now.** Checking `is_active` only at sign-in leaves the old session working. Here it's part of every rule, so the next query returns nothing.

**`SECURITY DEFINER` needs an empty `search_path`.** These functions run with the owner's rights. Without a fixed path, a caller could put a fake `students` table in front of the real one. A path such as `app` isn't enough: Postgres looks for temporary tables first, and by default anyone may make one. With an empty path, every name has to be written in full.

**A view ignores all of this.** It reads its tables as the person who made it, normally the owner, who sees every row. One view for a class list would show every family everything. It needs `security_invoker`, which came with Postgres 15.

## How it's tested

Every test opens a connection *as* a person and asks the database directly, with no website in between. Some of the checks look at the whole schema, such as "everything that can be read follows row-level security", so they also cover tables and views that don't exist yet.
