def to_markdown(b: dict) -> str:
    r, notes = b["recommendations"], b["run_notes"]
    out = ["# Talent market brief", "", b["summary"], "",
           f"## Hiring outlook: {b['hiring_outlook']}", "", b["outlook_reason"], "",
           "## Insights", ""]
    for i in b["insights"]:
        links = " ".join(f"[{k}]({u})" for k, u in enumerate(i["evidence"], 1))
        out.append(f"- **{i['confidence']}** ({i['postings']} postings): {i['finding']} {links}")
    out += ["", "## Recommendations", "", f"- Job title: {r['job_title']}",
            f"- Salary band: {r['salary_band']}",
            f"- Lead with: {', '.join(r['top_skills']) or 'not determined'}",
            "", "## Run notes", "",
            f"- Request: {notes['request']}",
            f"- Postings fetched / analysed: {notes['postings_fetched']} / {notes['postings_analysed']}"]
    for qa in notes["questions_and_answers"]:
        out.append(f"- Asked: {' / '.join(qa['questions'])} Answered: {qa['answers']}")
    out += [f"- {a}" for a in notes["assumptions"]]
    out += ["", "Job data: [The Adzuna API](https://www.adzuna.co.uk/)"]
    return "\n".join(out) + "\n"
