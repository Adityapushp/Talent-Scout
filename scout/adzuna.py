"""Adzuna search exposed as a LangChain tool. Errors are returned, never raised."""
import os
import time
from typing import Annotated

import requests
from langchain_core.tools import InjectedToolArg, tool

COUNTRIES = {"at": "EUR", "au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD", "ch": "CHF",
             "de": "EUR", "es": "EUR", "fr": "EUR", "gb": "GBP", "in": "INR", "it": "EUR",
             "mx": "MXN", "nl": "EUR", "nz": "NZD", "pl": "PLN", "sg": "SGD", "us": "USD",
             "za": "ZAR"}


def request(country: str, page: int, params: dict, attempts: int = 4) -> dict:
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
    auth = {"app_id": os.getenv("ADZUNA_APP_ID"), "app_key": os.getenv("ADZUNA_APP_KEY")}
    error = "unknown error"
    for i in range(attempts):
        wait = 2 ** (i + 1)
        try:
            r = requests.get(url, params={**auth, **params}, timeout=20)
            if r.status_code == 200:
                return r.json()
            error = f"HTTP {r.status_code}"
            if r.status_code != 429 and r.status_code < 500:
                break  # bad key or bad query: retrying cannot help
            if r.headers.get("Retry-After", "").isdigit():
                wait = min(int(r.headers["Retry-After"]), 60)
        except (requests.RequestException, ValueError) as exc:
            error = type(exc).__name__  # str(exc) could leak the API key in the URL
        if i < attempts - 1:
            time.sleep(wait)
    return {"error": error}


def _posting(j: dict) -> dict:
    return {"id": str(j.get("id")), "title": j.get("title") or "",
            "company": (j.get("company") or {}).get("display_name") or "Unknown",
            "location": (j.get("location") or {}).get("display_name") or "",
            "description": j.get("description") or "",
            "salary_min": j.get("salary_min"), "salary_max": j.get("salary_max"),
            "predicted": str(j.get("salary_is_predicted", "0")) == "1",
            "created": j.get("created") or "", "url": j.get("redirect_url") or ""}


@tool(response_format="content_and_artifact")
def search_jobs(title: str,
                country: Annotated[str, InjectedToolArg],
                where: Annotated[str, InjectedToolArg],
                max_days_old: Annotated[int, InjectedToolArg],
                page: int = 1):
    """Fetch one page (up to 50) of live job postings for a job title.
    Call again with page=2, 3... or another title variant to collect more."""
    params = {"title_only": title, "results_per_page": 50, "max_days_old": max_days_old}
    if where:
        params["where"] = where
    data = request(country, max(page, 1), params)
    if "error" in data:
        return f"Search failed: {data['error']}", {"error": data["error"], "postings": []}
    posts = [_posting(j) for j in data.get("results", [])]
    total = int(data.get("count", 0))
    return (f"{len(posts)} postings on page {page} for '{title}'; {total} match in total.",
            {"postings": posts, "total": total})
