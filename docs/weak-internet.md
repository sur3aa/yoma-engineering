# Work that survives a power cut

## The path of one piece of writing

1. The student presses send. The work is saved on the phone first, with a new random id, and then sent.
2. The server takes a lock for that student, looks for a receipt with that id, and finds none.
3. It saves the work and the receipt in the same transaction.
4. The answer goes back, and the phone deletes its copy.

If anything breaks between 1 and 4, the phone still has the work and sends it again with the same id. The server finds the receipt and returns the first answer.

```mermaid
sequenceDiagram
    participant Phone
    participant Server
    Phone->>Phone: keep the work, id 7f3a
    Phone->>Server: save 7f3a
    Server->>Server: save the work and a receipt
    Server--xPhone: "saved" (the connection drops)
    Note over Phone: still has 7f3a, so tries again
    Phone->>Server: save 7f3a
    Server->>Server: there's already a receipt
    Server->>Phone: "saved", the same answer as before
```

## Why the details are the way they are

**The receipt and the work are one transaction.** If the work is refused, there's no receipt either, so it can be fixed and sent again under the same id.

**There's a lock as well as a primary key.** The primary key alone stops a second copy. But the slower tab gets a database error, not an answer, so it would go on sending for ever.

**The id belongs to a student.** Receipts are looked up by student *and* id. Otherwise, sending someone else's id would return their answer and quietly lose your own work.

**An id belongs to one piece of work.** If the answer is lost and the student then changes a line, the old id would bring back "saved" for words the server never saw, and the phone would delete them. Yoma's app makes a new id each time something is handed in. The lab doesn't rely on that: the receipt keeps a fingerprint of the words, and other words under the same id are refused, so the phone keeps them.

**The phone sends an age, not a date.** A phone with the wrong year still knows that 3,600 seconds have passed. An age below zero counts as now. Anything over a week old counts for the day it arrives.

**Days are Libyan days.** The server runs on UTC, two hours behind. A lesson finished at half past midnight in Tripoli would count for the day before, and break a practice streak the child had kept.

## What the lab leaves out

The phone's side. In Yoma it also handles shared phones: brothers and sisters often use one, so each piece of waiting work is stored under the student who did it, and never sent while someone else is signed in. That part is tested in a real Chrome with the network switched off.
