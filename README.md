# Talent Market Scout Agent

A LangGraph agent that turns a hiring request into an evidence-backed market brief: demand, pay,
skills, a recommendation and a hiring outlook. It asks before guessing and lets you approve its plan.

## Setup
Python 3.10+, a free [Adzuna key](https://developer.adzuna.com/) and a Gemini API key.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # fill in the keys
```

Free tier: requests are throttled to `LLM_RPM` (default 8), so a run can take a minute or two.

## Run
```bash
streamlit run app.py
python cli.py "Data Analyst, Bangalore" --auto-approve --save samples/clear
python cli.py "Engineer, Texas" --save samples/ambiguous
pytest        # offline: fake LLM and fake jobs API, no keys needed
```
To deploy, point Streamlit Community Cloud at `app.py` and add the `.env` values as secrets.

## Graph
```mermaid
flowchart TD
  S([start]) --> intake
  intake -- unclear --> clarify["clarify (interrupt)"] --> intake
  intake -- clear --> plan --> review["review_plan (interrupt)"] --> fetch["fetch (tool calling)"]
  fetch -- Send per batch --> analyse_batch --> gate
  fetch -- nothing new --> gate
  gate -- "under 30 relevant, retries < 2" --> broaden --> fetch
  gate -- otherwise --> aggregate --> write_brief --> E([end])
```

## Decisions
- **Screen, then route.** Each batch is checked for relevance and skills before the "enough postings?"
  decision, so it counts relevant postings, not raw search hits. Only new postings are analysed on a retry.
- **Python computes, the LLM words.** Counts, percentiles and confidence are code. A sentence quoting a
  number that is not in the computed facts is replaced with a template.
- **Skills are verified** against the posting text, merged by alias and counted once per posting.
- **Guardrailed tool calling.** The model picks titles and pages. Country, location and date range are
  injected from the approved plan.
- **Pay** excludes Adzuna's predicted salaries. No salary-product endpoints are used.
- **Retry 1** widens the date window; **retry 2** widens the location to the whole country.
- **Memory:** a SQLite LangGraph Store remembers your currency across runs.

## Confidence thresholds
`n` is relevant postings, or postings disclosing pay for the pay row. A broadened search caps at Medium.

| Insight | High | Medium |
|---|---|---|
| Demand, recency | n ≥ 50 | n ≥ 15 |
| Employers | n ≥ 50 and ≥ 10 employers | n ≥ 15 |
| Pay | n ≥ 30, ≥ 40% disclose, IQR ≤ 60% of median | n ≥ 10 |
| Skills | n ≥ 50 and top skill ≥ 30% | n ≥ 15 and top skill ≥ 15% |

Everything else is Low. Fifty postings makes a single employer or duplicate much less influential;
these are judgement calls, not statistical guarantees.

## Known limitations
- Adzuna covers a limited set of countries and returns shortened descriptions, so skills are undercounted.
- Hourly, monthly and annual pay is inferred from magnitude; exchange rates are static approximations.
- Work mode is recorded but not enforced.
- The outlook is an LLM judgement; there is no candidate-supply data.
- Paused runs live in memory and are lost on restart.
