"""Runs the real graph with a fake LLM and fake Adzuna: no keys or network needed."""
from datetime import datetime, timezone

import pytest
from langchain_core.messages import AIMessage
from langgraph.types import Command

from scout import adzuna, analysis, llm, schemas
from scout.graph import build_graph


class Fake:
    def __init__(self, fn):
        self.invoke = fn


def fake_structured(schema):
    def run(x):
        if schema is schemas.HiringSpec:
            vague = '"answers": []' in x[1].content and "Engineer" in x[1].content
            return schema(role="Data Analyst", location="Bangalore", country="in", where="Bangalore",
                          questions=["Which kind of engineer?"] if vague else [])
        if schema is schemas.SearchPlan:
            return schema(titles=["Data Analyst"], country="in")
        if schema is schemas.BatchAnalysis:
            n = x[1].content.count("\n[") + 0
            return schema(items=[{"n": i, "relevant": True, "skills": ["postgres", "Rust"]}
                                 for i in range(n)])
        return schema(summary="There are 999999 jobs.", findings=[], suggested_title="Data Analyst",
                      outlook="Competitive", outlook_reason="Many employers.")
    return Fake(run)


def fake_tools(tools):
    def run(messages):
        if len(messages) > 2:
            return AIMessage("done")
        return AIMessage("", tool_calls=[
            {"name": "search_jobs", "args": {"title": "Data Analyst", "page": p}, "id": str(p)}
            for p in range(1, 6)])
    return Fake(run)


def api(count):
    def request(country, page, params):
        start = (page - 1) * 50
        now = datetime.now(timezone.utc).isoformat()
        return {"count": count, "results": [
            {"id": i, "title": "Data Analyst", "company": {"display_name": f"Co{i}"},
             "description": "PostgreSQL required", "salary_min": 800000, "salary_max": 1000000,
             "created": now} for i in range(start, min(start + 50, count))]}
    return request


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(llm, "structured", fake_structured)
    monkeypatch.setattr(llm, "tool_model", fake_tools)


def start(tmp_path, request, **extra):
    graph = build_graph(str(tmp_path / "m.sqlite"))
    config = {"configurable": {"thread_id": "t"}}
    state = {"request": request, "auto_approve": True, "details": {}, **extra}
    return graph, config, graph.invoke(state, config)


def test_large_run_batches_and_rejects_invented_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(adzuna, "request", api(250))
    brief = start(tmp_path, "Data Analyst, Bangalore")[2]["brief"]
    assert brief["run_notes"]["postings_analysed"] == 250
    assert "999999" not in brief["summary"]
    assert brief["recommendations"]["top_skills"] == ["PostgreSQL"]  # Rust not in text
    assert brief["market"]["pay"]["median"] == 900000


def test_clarify_pause_and_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(adzuna, "request", api(60))
    graph, config, result = start(tmp_path, "Engineer, Texas")
    assert result["__interrupt__"][0].value["type"] == "clarify"
    brief = graph.invoke(Command(resume=["Data"]), config)["brief"]
    assert brief["run_notes"]["questions_and_answers"][0]["answers"] == ["Data"]


def test_plan_review_edit(tmp_path, monkeypatch):
    monkeypatch.setattr(adzuna, "request", api(60))
    graph, config, result = start(tmp_path, "Data Analyst", auto_approve=False)
    assert result["__interrupt__"][0].value["type"] == "plan"
    brief = graph.invoke(Command(resume={"max_days_old": 7}), config)["brief"]
    assert brief["run_notes"]["search_plan"]["max_days_old"] == 7


@pytest.mark.parametrize("request_fn", [api(3), api(0), lambda *a: {"error": "HTTP 429"}])
def test_thin_or_failing_api_retries_twice(tmp_path, monkeypatch, request_fn):
    monkeypatch.setattr(adzuna, "request", request_fn)
    result = start(tmp_path, "Data Analyst")[2]
    assert result["retries"] == 2 and result["brief"]["run_notes"]["assumptions"]


def test_salary_rules():
    base = {"salary_min": 30, "salary_max": 30, "predicted": False}
    assert analysis.annual_salary(base, "USD") == 62400
    assert analysis.annual_salary({**base, "predicted": True}, "USD") is None
