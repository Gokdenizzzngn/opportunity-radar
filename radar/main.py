"""Entry point: fetch -> dedupe -> prefilter -> LLM assess -> report."""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import report
from .filters import prefilter
from .scorer import BackendError, make_scorer
from .sources import fetch_all
from .store import Store

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser(description="Find and rank remote jobs that fit your profile.")
    ap.add_argument("--profile", default=ROOT / "config" / "profile.yaml", type=Path)
    ap.add_argument("--max-llm", type=int, default=25, help="Max new jobs sent to Claude per run")
    ap.add_argument("--dry-run", action="store_true", help="Skip Claude; just show prefiltered jobs")
    ap.add_argument("--out", default=ROOT / "output", type=Path)
    ap.add_argument("--backend", choices=["claude-code", "api"],
                    default=os.environ.get("RADAR_BACKEND", "claude-code"),
                    help="claude-code: local CLI on your subscription (default); api: Claude API key")
    ap.add_argument("--open", action="store_true", help="Open the HTML report when done")
    args = ap.parse_args()

    profile = yaml.safe_load(args.profile.read_text(encoding="utf-8"))
    jobs, errors = fetch_all(profile.get("sources", ["remoteok", "remotive", "weworkremotely"]))
    print(f"Fetched {len(jobs)} jobs" + (f" ({len(errors)} source errors)" if errors else ""))

    store = Store(args.out / "radar.db")
    fresh = [j for j in jobs if not store.is_known(j.key)]
    passed = prefilter(fresh, profile, limit=len(fresh))
    candidates = passed[:args.max_llm]
    # Jobs that passed the filter but did not fit in today's limit stay unseen for tomorrow.
    passed_keys = {j.key for j, _ in passed}
    print(f"{len(fresh)} new, {len(passed)} passed the keyword filter, assessing {len(candidates)}")

    if args.dry_run:
        for job, s in candidates:
            print(f"  [{s:>2}] {job.title} — {job.company} ({job.source})")
        return

    started = datetime.now(timezone.utc)
    try:
        scorer = make_scorer(args.backend)
    except BackendError as exc:
        sys.exit(f"Cannot start: {exc}")
    print(f"Assessing with backend: {args.backend}")
    for i, (job, _) in enumerate(candidates, 1):
        try:
            a = scorer.assess(job, profile)
        except BackendError as exc:
            sys.exit(f"Stopped: {exc}")
        except Exception as exc:  # one bad job must not lose the whole run
            print(f"  ! {job.title}: {exc}")
            continue
        store.save(job.key, asdict(job), a.model_dump() if a else None)
        if a:
            print(f"  {i:>2}. {a.verdict:<5} {a.fit_score:>3}  {job.title} — {job.company}")

    # Mark only prefilter rejects as seen, so they are not re-checked tomorrow.
    for job in fresh:
        if job.key not in passed_keys:
            store.save(job.key, asdict(job), None)

    results = store.recent((started - timedelta(seconds=1)).isoformat())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.html").write_text(report.to_html(results, errors), encoding="utf-8")
    (args.out / "report.md").write_text(report.to_markdown(results, errors), encoding="utf-8")
    print(f"Report: {args.out / 'report.html'}")
    if args.open:
        import webbrowser
        webbrowser.open((args.out / "report.html").resolve().as_uri())


if __name__ == "__main__":
    main()
