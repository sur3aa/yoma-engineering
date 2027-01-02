# Tests that could not fail

All 49 tests in this repository passed. Then I asked of each rule: if I broke it, would a test turn red? For these, the answer was no.

| If someone did this | The old tests | Now |
| --- | --- | --- |
| Used UTC instead of Libyan time | Passed for 22 hours out of 24, because the two places usually share a date | One test always uses work done at 1 am in Libya, when it's still yesterday in UTC |
| Added a view over the students table | Only looked at tables. The view would show every row to everyone signed in | Views, materialized views and partitioned tables are checked too |
| Gave a function the path `app` | Only asked whether a path was set | The path has to be empty |
| Let work count for its own day up to 30 days late, not 7 | Tried 2 days and 40 days, and nothing near the limit | Tries 6 days and 8 days |
| Sent other words under an id that had been used | Nobody had tried it. The answer was "saved", and the new words were gone | Refused, so the phone keeps them |

The last one was a fault in the lab itself, not only in its tests. Yoma's app was safe from it, because it makes a new id each time.

The first is the one I'd look for in other projects. A test that depends on the time of day can be green all week and still prove nothing.
