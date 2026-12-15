# Talent Market Scout: write-up

## Architecture
A `StateGraph` with a typed `ScoutState`: request inputs (`request`, `details`, `auto_approve`),
understanding (`spec`, `qa`, `clarify_rounds`, `plan`), evidence (`postings`, `analyses`, `total_count`,
`retries`) and output (`facts`, `notes`, `brief`). `postings` and `analyses` use a merge reducer so
parallel `Send` workers can write safely; `qa` and `notes` append. Routing is in conditional edges, not
hidden in prompts. The LLM handles language (parsing, planning, tool use, skill extraction, narrative);
Python handles anything numeric. I analyse before the sufficiency check so it counts relevant postings.

## Human in the loop
`clarify` calls `interrupt()` when role or location is ambiguous, at most twice; after that the agent
proceeds and records the assumption. It resumes with `Command(resume=answers)` on the same thread.
An interrupted node re-runs from its start on resume, so `clarify` contains no LLM or API call.
`review_plan` is a second pause to approve or edit the plan; invalid edits are ignored and noted.

## Failure modes
- **Undercounted skills:** Adzuna descriptions are truncated.
- **Pay can be thin or wrong:** many postings disclose none, and the hourly/monthly/annual guess can
  misread values near a boundary.
- **Relevance is an LLM judgement** and may accept adjacent roles.
- **The number guard is shallow:** it checks that a quoted number exists in the facts, not that it is
  attached to the right claim. Non-numeric claims are not verified.
- **Outlook is weak evidence:** postings show employer demand, not talent supply.
- **Deduplication misses** reposts with altered titles and can merge two real openings with identical
  title, company and location.
- **A failed batch** is noted and left out unless a retry pass picks it up.

## What's next
A labelled set of about 100 postings to measure relevance and skill accuracy; a second jobs source;
full descriptions where an API licenses them; live exchange rates; a persistent checkpointer;
tracing and cost tracking.
