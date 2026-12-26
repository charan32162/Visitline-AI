# Recorded results · 27 December 2026, IST

This table reflects [demo.json](demo.json), recorded on 26 December 2026 with the local GGUF model and both databases. The program computes tomorrow at runtime. The first eight rows cover the required cases.

| ID | Customer input | Outcome | Slot and reason |
|---|---|---|---|
| 01 | Ravi presses 7 | wrong_key | Hold Noor at 09:00. The key does not express consent. |
| 02 | Mina does not answer | no_answer | Hold Dev at 09:00. Save a null key and a no-answer event. |
| 03 | Neha presses 1, then says she will be away | away | Release Asha at 09:00. Ask a human to arrange a different day. |
| 04 | Kabir asks for sometime after lunch | clarify | Hold Asha at 11:00. No precise window was supplied. |
| 05 | Isha requests 14:00 | full | All three technicians have reservations at 14:00. Keep Dev at 11:00 on hold. |
| 06 | Arun reports a burning smell | urgent | Hold Noor at 11:00 and create an immediate-priority ticket. |
| 07 | Sana asks the total repair price | unknown | Hold Asha at 14:00. No FAQ source covers total cost, so request a human quote. |
| 08 | Kiran asks for no more calls | do_not_call | Hold Dev at 14:00. Persist the opt-out and forbid phone contact on the ticket. |
| 09 | Leela presses 2 | cancelled | Release Dev at 16:00. |
| 10 | Raj confirms in English and asks about inspection | confirmed | Keep Noor at 14:00. FAQ F01 quotes ₹299 for inspection only. |

## Schedule returned by PostgreSQL

| Technician | Time | Customer | Source |
|---|---|---|---|
| Asha | 09:00 | Anu | First compatible waiting customer for Neha’s window |
| Dev | 16:00 | Tara | First compatible waiting customer for Leela’s window |
| Noor | 14:00 | Raj | Complete original confirmation |

Vijay accepts only 11:00. Jai ranks behind Tara for 16:00. Both stay on the list. Seven rows are on hold, three are ready and two of twelve possible windows were never booked. Eight handoffs include Neha, whose released slot is no longer held.

## Verification

The suite passed 28 checks with database integration enabled. A separate scenario changed Isha’s request to 16:00. Asha accepted the move and Vijay took the released 11:00 slot. Two concurrent SQL connections then competed for one empty technician slot in a dedicated test. One transaction committed and the other hit schedule_pkey. The test removes its temporary row.

The retry test replays an already-present document from the SQL outbox and verifies a single MongoDB document remains. The missing-reservation trace intentionally fails separately from these passing tests.
