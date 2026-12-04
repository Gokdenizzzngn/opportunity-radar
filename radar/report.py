"""Render results as a self-contained HTML report and a Markdown digest."""
from __future__ import annotations

import html
from datetime import date

VERDICT_ORDER = {"apply": 0, "maybe": 1, "skip": 2}


def _sorted(results: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    return sorted(results, key=lambda r: (VERDICT_ORDER.get(r[1]["verdict"], 3), -r[1]["fit_score"]))


def to_markdown(results: list[tuple[dict, dict]], errors: dict[str, str]) -> str:
    lines = [f"# Opportunity Radar — {date.today().isoformat()}", ""]
    picks = [r for r in _sorted(results) if r[1]["verdict"] != "skip"]
    lines.append(f"**{len(picks)}** worth a look out of {len(results)} assessed.\n")
    for job, a in picks:
        lines += [
            f"## [{job['title']}]({job['url']}) — {job['company']}",
            f"`{a['verdict'].upper()}` · fit **{a['fit_score']}** · {a['seniority']} · {job['source']}",
            "",
            a["reason"],
            "",
            f"**Missing:** {', '.join(a['missing_skills']) or '—'}",
            "",
            "<details><summary>Pitch draft</summary>\n\n" + a["pitch"] + "\n\n</details>",
            "",
        ]
    if errors:
        lines.append("### Source errors")
        lines += [f"- {k}: {v}" for k, v in errors.items()]
    return "\n".join(lines)


def to_html(results: list[tuple[dict, dict]], errors: dict[str, str]) -> str:
    esc = html.escape
    cards = []
    for job, a in _sorted(results):
        cards.append(f"""
<article class="card {esc(a['verdict'])}">
  <header>
    <a href="{esc(job['url'])}" target="_blank" rel="noopener">{esc(job['title'])}</a>
    <span class="score">{a['fit_score']}</span>
  </header>
  <p class="meta">{esc(job['company'])} · {esc(job.get('location') or 'Remote')} · {esc(job['source'])}
     · <b>{esc(a['verdict'])}</b> · {esc(a['seniority'])}</p>
  <p>{esc(a['reason'])}</p>
  <p class="skills"><b>Match:</b> {esc(', '.join(a['matching_skills']) or '—')}<br>
     <b>Missing:</b> {esc(', '.join(a['missing_skills']) or '—')}</p>
  {f'<details><summary>Pitch draft</summary><p>{esc(a["pitch"])}</p></details>' if a['pitch'] else ''}
</article>""")
    err = "".join(f"<li>{esc(k)}: {esc(v)}</li>" for k, v in errors.items())
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Opportunity Radar</title>
<style>
:root {{ --bg:#f7f7f5; --fg:#1d1d1b; --card:#fff; --muted:#6b6b66; --apply:#1f7a4d; --maybe:#b7791f; --skip:#9a9a94; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#161615; --fg:#ececea; --card:#222220; --muted:#a0a09a; }} }}
body {{ margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 system-ui,sans-serif; }}
main {{ max-width:860px; margin:0 auto; padding:24px 16px; }}
.card {{ background:var(--card); border-left:4px solid var(--skip); border-radius:8px; padding:14px 18px; margin:12px 0; }}
.card.apply {{ border-color:var(--apply); }} .card.maybe {{ border-color:var(--maybe); }} .card.skip {{ opacity:.6; }}
header {{ display:flex; justify-content:space-between; gap:12px; font-weight:600; }}
a {{ color:inherit; }} .score {{ font-variant-numeric:tabular-nums; }}
.meta,.skills {{ color:var(--muted); font-size:13px; }}
</style></head><body><main>
<h1>Opportunity Radar — {date.today().isoformat()}</h1>
<p>{len(results)} jobs assessed.</p>
{''.join(cards)}
{f'<h3>Source errors</h3><ul>{err}</ul>' if err else ''}
</main></body></html>"""
