# Talent Market Scout Agent

A LangGraph agent that turns a hiring request into an evidence-backed market brief: demand, pay,
skills, a recommendation and a hiring outlook. It asks before guessing and can let you approve its plan.

**Live app: https://talent-scouts.streamlit.app/**
It runs on free-tier API keys, so it can be slow or hit rate limits. If a run fails, wait a minute and retry.

## Setup
Python 3.10+, a free [Adzuna key](https://developer.adzuna.com/signup) and a free
[Gemini API key](https://aistudio.google.com/apikey).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env, then fill in the keys
```

Free tier: requests are throttled to `LLM_RPM` (default 8), so a run can take a minute or two.

## Run
```bash
streamlit run app.py
python cli.py "Data Analyst, Bangalore" --auto-approve --save samples/clear
python cli.py "Engineer, Texas" --save samples/ambiguous
python -m pytest -q              # offline: fake LLM and fake jobs API, no keys needed
```
The web app skips the plan review unless you tick **Let me review the search plan**.
To deploy, point Streamlit Community Cloud at `app.py` and add the `.env` values as secrets
(TOML format, e.g. `GOOGLE_API_KEY = "..."`).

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
- **Python computes, the LLM words.** Counts, percentiles and confidence are code. The demand finding is
  always code-written; other sentences quoting a number not in the computed facts are replaced with a template.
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

Everything else is Low. These are judgement calls, not statistical guarantees.

## Known limitations
- Adzuna covers a limited set of countries and returns shortened descriptions, so skills are undercounted.
- Pay is often undisclosed (for example in India). Hourly, monthly and annual pay is inferred from
  magnitude; exchange rates are static approximations.
- Work mode is recorded but not enforced.
- The outlook is an LLM judgement; there is no candidate-supply data.
- Paused runs live in memory and are lost on restart.

Job data: [The Adzuna API](https://www.adzuna.co.uk/)
