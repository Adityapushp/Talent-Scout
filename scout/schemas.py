"""Graph state and the Pydantic contracts used for structured output."""
from operator import add
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field

Confidence = Literal["High", "Medium", "Low"]
Outlook = Literal["Favourable", "Competitive", "Hard to fill"]


class HiringSpec(BaseModel):
    role: str = Field("", description="Specific job title, empty if unknown")
    location: str = Field("", description="Location as the user meant it")
    country: str = Field("", description="ISO 2-letter lowercase country code")
    where: str = Field("", description="City or state; empty means whole country")
    seniority: str = ""
    work_mode: str = Field("", description="remote, hybrid, on-site or empty")
    currency: str = Field("", description="ISO currency ONLY if the user asked for one")
    questions: list[str] = Field(default_factory=list, max_length=3,
                                 description="Only for blocking ambiguity")
    assumptions: list[str] = Field(default_factory=list)


class SearchPlan(BaseModel):
    titles: list[str] = Field(min_length=1, max_length=5)
    country: str
    where: str = ""
    max_days_old: int = Field(30, ge=1, le=180)
    target: int = Field(150, ge=30, le=300)


class PostingAnalysis(BaseModel):
    n: int = Field(description="Number of the posting in the batch")
    relevant: bool = Field(description="Is it really the requested role?")
    skills: list[str] = Field(default_factory=list,
                              description="Skills literally mentioned in the text")


class BatchAnalysis(BaseModel):
    items: list[PostingAnalysis]


class Finding(BaseModel):
    metric: Literal["demand", "recency", "employers", "pay", "skills"]
    text: str


class Narrative(BaseModel):
    summary: str = Field(description="2-3 sentences")
    findings: list[Finding]
    suggested_title: str = Field(description="Job title to put on the job ad, e.g. 'Data Analyst'. Not a heading for this brief.")
    outlook: Outlook
    outlook_reason: str = Field(description="One line")


class Insight(BaseModel):
    metric: str
    finding: str
    confidence: Confidence
    postings: int
    evidence: list[str] = Field(default_factory=list)


class Recommendations(BaseModel):
    job_title: str
    salary_band: str
    top_skills: list[str]


class Brief(BaseModel):
    summary: str
    market: dict
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: Outlook
    outlook_reason: str
    run_notes: dict


def merge(old: dict, new: dict) -> dict:
    """Reducer: lets parallel nodes add entries without overwriting each other."""
    return {**(old or {}), **(new or {})}


class ScoutState(TypedDict, total=False):
    request: str                          # raw hiring request
    details: dict                         # optional fields supplied by UI/CLI
    auto_approve: bool                    # skip the plan review pause
    spec: dict                            # parsed HiringSpec
    qa: Annotated[list, add]              # clarifying questions and answers
    clarify_rounds: int                   # caps the clarify loop
    plan: dict                            # current SearchPlan
    retries: int                          # broadening attempts used (max 2)
    postings: Annotated[dict, merge]      # id -> posting, deduplicated
    analyses: Annotated[dict, merge]      # id -> {relevant, skills}
    total_count: int                      # jobs the API reports for the search
    notes: Annotated[list, add]           # assumptions and failures
    facts: dict                           # numbers computed in Python
    brief: dict                           # final Brief
