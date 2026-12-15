"""Pure functions. Every number in the brief is computed here, not by the LLM."""
import re
import statistics
from collections import Counter
from datetime import datetime, timezone

# Approximate static units per 1 USD. Verify before client use.
FX = {"USD": 1, "GBP": .75, "EUR": .86, "INR": 90, "CAD": 1.38, "AUD": 1.5, "SGD": 1.29,
      "NZD": 1.72, "CHF": .8, "PLN": 3.65, "BRL": 5.4, "MXN": 18, "ZAR": 17}
# (below this is hourly, below this is monthly, otherwise annual)
PERIOD = {"INR": (3000, 100_000), "MXN": (1000, 60_000), "ZAR": (1000, 80_000)}
ALIASES = {"postgres": "PostgreSQL", "postgresql": "PostgreSQL", "js": "JavaScript",
           "javascript": "JavaScript", "ts": "TypeScript", "typescript": "TypeScript",
           "reactjs": "React", "react.js": "React", "react": "React", "nodejs": "Node.js",
           "node.js": "Node.js", "node": "Node.js", "powerbi": "Power BI",
           "power bi": "Power BI", "ms excel": "Excel", "microsoft excel": "Excel",
           "excel": "Excel", "amazon web services": "AWS", "aws": "AWS", "k8s": "Kubernetes",
           "kubernetes": "Kubernetes", "ml": "Machine Learning",
           "machine learning": "Machine Learning", "golang": "Go", "sql": "SQL"}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", text.lower()).strip()


def dedupe(new: list[dict], existing: dict) -> dict:
    def key(p):
        return tuple(_norm(p[k]) for k in ("title", "company", "location"))
    seen = {key(p) for p in existing.values()}
    out = {}
    for p in new:
        if p["id"] not in existing and p["id"] not in out and key(p) not in seen:
            out[p["id"]] = p
            seen.add(key(p))
    return out


def canonical_skills(skills: list[str], text: str) -> list[str]:
    """Merge spellings, count once per posting, drop skills absent from the text."""
    text = text.lower()

    def present(term):
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text)

    found = {}
    for raw in skills:
        low = raw.strip().lower()
        name = ALIASES.get(low, raw.strip())
        variants = {low, name.lower()} | {a for a, c in ALIASES.items() if c == name}
        if low and any(present(v) for v in variants):
            found[name.lower()] = name
    return sorted(found.values())


def annual_salary(p: dict, currency: str) -> float | None:
    """Midpoint, annualised. Adzuna's predicted salaries are NOT employer pay."""
    values = [v for v in (p.get("salary_min"), p.get("salary_max")) if v and v > 0]
    if p.get("predicted") or not values:
        return None
    mid = sum(values) / len(values)
    hourly, monthly = PERIOD.get(currency, (500, 15_000))
    if mid < hourly:
        mid *= 2080
    elif mid < monthly:
        mid *= 12
    usd = mid / FX.get(currency, 1)
    return mid if 3000 <= usd <= 1_000_000 else None


def _level(high: bool, medium: bool) -> str:
    return "High" if high else "Medium" if medium else "Low"


def compute_facts(postings: list[dict], analyses: dict, source: str, target: str,
                  total: int, broadened: bool) -> dict:
    rel = [p for p in postings if analyses.get(p["id"], {}).get("relevant")]
    n = len(rel)
    now = datetime.now(timezone.utc)
    ages = []
    for p in rel:
        try:
            when = datetime.fromisoformat(p["created"].replace("Z", "+00:00"))
            ages.append((now - when).days)
        except (ValueError, TypeError):
            pass
    pct = lambda x: round(100 * x / n) if n else 0
    employers = Counter(p["company"] for p in rel if p["company"] != "Unknown")
    skills = Counter(s for p in rel for s in analyses[p["id"]]["skills"])
    rate = FX.get(target, 1) / FX.get(source, 1)
    paid = [(p, s * rate) for p in rel if (s := annual_salary(p, source))]
    pay = {"currency": target, "period": "year", "disclosed": len(paid),
           "disclosed_pct": pct(len(paid))}
    if len(paid) >= 5:
        q1, med, q3 = statistics.quantiles([s for _, s in paid], n=4, method="inclusive")
        pay.update(p25=round(q1), median=round(med), p75=round(q3))
    top = skills.most_common(10)
    share = pct(top[0][1]) if top else 0
    spread = (pay["p75"] - pay["p25"]) / pay["median"] if "median" in pay else 9
    confidence = {
        "demand": _level(n >= 50, n >= 15),
        "recency": _level(len(ages) >= 50, len(ages) >= 15),
        "employers": _level(n >= 50 and len(employers) >= 10, n >= 15),
        "pay": _level(len(paid) >= 30 and pay["disclosed_pct"] >= 40 and spread <= .6,
                      len(paid) >= 10),
        "skills": _level(n >= 50 and share >= 30, n >= 15 and share >= 15),
    }
    if broadened:  # mixed scope, so never claim High
        confidence = {k: "Medium" if v == "High" else v for k, v in confidence.items()}
    ids = lambda items: [p["url"] for p in items if p["url"]][:3]
    return {
        "demand": {"relevant": n, "fetched": len(postings), "api_total": total},
        "recency": {"dated": len(ages), "last_14_days": sum(a <= 14 for a in ages),
                    "last_14_days_pct": pct(sum(a <= 14 for a in ages)),
                    "median_age_days": round(statistics.median(ages)) if ages else None},
        "employers": {"distinct": len(employers), "top": employers.most_common(5)},
        "pay": pay,
        "skills": {"top": [{"skill": s, "postings": c, "pct": pct(c)} for s, c in top]},
        "confidence": confidence,
        "support": {"demand": n, "recency": len(ages), "employers": n,
                    "pay": len(paid), "skills": n},
        "evidence": {"demand": ids(rel), "recency": ids(rel),
                     "employers": ids([p for p in rel if employers and
                                       p["company"] == employers.most_common(1)[0][0]]),
                     "pay": ids([p for p, _ in paid]),
                     "skills": ids([p for p in rel if top and
                                    top[0][0] in analyses[p["id"]]["skills"]])},
    }


def numbers_ok(text: str, facts: dict) -> bool:
    """Reject any LLM sentence quoting a number that Python did not compute."""
    def nums(s):
        return {float(x.replace(",", "")) for x in re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", s)}
    return nums(text) <= nums(repr(facts)) | {14.0}


def template(metric: str, f: dict) -> str:
    d, r, e, p, s = (f[k] for k in ("demand", "recency", "employers", "pay", "skills"))
    if metric == "pay":
        if "median" not in p:
            return f"Only {p['disclosed']} postings disclose pay; too few for a range."
        return (f"Median pay is {p['currency']} {p['median']:,} a year "
                f"(middle half {p['p25']:,} to {p['p75']:,}); {p['disclosed_pct']}% disclose pay.")
    return {
        "demand": f"{d['relevant']} relevant postings analysed out of {d['fetched']} fetched.",
        "recency": f"{r['last_14_days_pct']}% of dated postings are from the last 14 days.",
        "employers": "Top employers: " + (", ".join(f"{a} ({b})" for a, b in e["top"]) or "none") + ".",
        "skills": "Most requested: " + (", ".join(
            f"{x['skill']} ({x['pct']}%)" for x in s["top"][:5]) or "none") + ".",
    }[metric]
