import argparse
import json
import uuid
from pathlib import Path

from langgraph.types import Command

from scout.graph import build_graph
from scout.render import to_markdown


def ask_edits():
    while True:
        raw = input('Enter to approve, or JSON edits (e.g. {"where": "Austin"}):\n> ').strip()
        if not raw:
            return "approve"
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            print("Not valid JSON, try again.")


def main():
    ap = argparse.ArgumentParser(description="Talent Market Scout")
    ap.add_argument("request")
    ap.add_argument("--currency", default="")
    ap.add_argument("--seniority", default="")
    ap.add_argument("--auto-approve", action="store_true", help="skip plan review")
    ap.add_argument("--save", help="folder for brief.json, brief.md, questions.json")
    a = ap.parse_args()

    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "max_concurrency": 3}
    step = {"request": a.request, "auto_approve": a.auto_approve,
            "details": {"currency": a.currency, "seniority": a.seniority}}
    while True:
        result = graph.invoke(step, config)
        if "__interrupt__" not in result:
            break
        ask = result["__interrupt__"][0].value
        if ask["type"] == "clarify":
            answers = [input(f"{q}\n> ") for q in ask["questions"]]
            step = Command(resume=answers)
        else:
            print(json.dumps(ask["plan"], indent=2))
            step = Command(resume=ask_edits())

    brief = result["brief"]
    print(to_markdown(brief))
    if a.save:
        out = Path(a.save)
        out.mkdir(parents=True, exist_ok=True)
        (out / "brief.json").write_text(json.dumps(brief, indent=2), encoding="utf-8")
        (out / "brief.md").write_text(to_markdown(brief), encoding="utf-8")
        (out / "questions.json").write_text(
            json.dumps(brief["run_notes"]["questions_and_answers"], indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
