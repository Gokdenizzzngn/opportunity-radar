"""Cheap, deterministic pre-filtering so only promising jobs reach the LLM."""
from __future__ import annotations

import re
from functools import lru_cache

from .sources import Job


@lru_cache(maxsize=512)
def _word(kw: str) -> re.Pattern:
    # Whole-word match so "ai" does not hit "maintain" and "sr" does not hit "src".
    return re.compile(rf"(?<![a-z0-9]){re.escape(kw.lower())}(?![a-z0-9])")


def keyword_score(job: Job, profile: dict) -> int:
    """Count weighted keyword hits; negative keywords disqualify."""
    text = f"{job.title} {' '.join(job.tags)} {job.description}".lower()
    title = job.title.lower()
    for bad in profile.get("exclude_keywords", []):
        if _word(bad).search(title):
            return -1
    score = 0
    for kw in profile.get("keywords", []):
        if _word(kw).search(title):
            score += 3
        elif _word(kw).search(text):
            score += 1
    return score


def location_ok(job: Job, profile: dict) -> bool:
    """Drop jobs restricted to regions the candidate cannot work from."""
    loc = (job.location or "").lower()
    if not loc:
        return True
    return not any(block.lower() in loc for block in profile.get("blocked_locations", []))


def prefilter(jobs: list[Job], profile: dict, limit: int) -> list[tuple[Job, int]]:
    seen_titles = set()
    ranked = []
    for job in jobs:
        sig = (job.title.lower().strip(), job.company.lower().strip())
        if sig in seen_titles:  # same job cross-posted on several boards
            continue
        seen_titles.add(sig)
        if not location_ok(job, profile):
            continue
        s = keyword_score(job, profile)
        if s >= profile.get("min_keyword_score", 2):
            ranked.append((job, s))
    ranked.sort(key=lambda p: p[1], reverse=True)
    return ranked[:limit]
