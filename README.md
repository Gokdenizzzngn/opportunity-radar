# Opportunity Radar

**Every morning, find the remote jobs that actually fit you, with a tailored pitch for each one.**

Opportunity Radar pulls fresh postings from several remote job boards, drops the obvious mismatches with a fast keyword filter, then asks Claude to judge each remaining job against your profile. You get a ranked report: *apply / maybe / skip*, a fit score, matching and missing skills, and a ready-to-edit cover note.

> 🇹🇷 Uzaktan iş ilanlarını her sabah otomatik tarar, profiline göre Claude ile puanlar ve en uygun ilanlar için başvuru taslağı yazar.

## How it works

```
RemoteOK ─┐
Remotive ─┼─► normalize ─► dedupe (SQLite) ─► keyword prefilter ─► Claude assess ─► HTML + Markdown report
WWR RSS ──┘                  seen before?        cheap, local        structured JSON
```

| Stage | Why |
|---|---|
| **Normalize** | Each board has its own format (JSON API, RSS). All become one `Job` dataclass. |
| **Dedupe** | A SQLite store remembers what was already assessed, so each run only pays for new postings. |
| **Prefilter** | Whole-word keyword scoring + seniority and region exclusions. Cuts ~500 postings to ~25 before any LLM call. |
| **Assess** | `client.messages.parse()` with a Pydantic schema returns validated JSON: fit score, verdict, skills gap, pitch. |
| **Report** | Self-contained HTML (light/dark) and a Markdown digest, also posted to the GitHub Actions run summary. |

A failing source never stops the run; it is listed under *Source errors* in the report.

## Quick start

```bash
python -m venv .venv && .venv/Scripts/activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m radar.main --dry-run     # fetch + filter only, no API calls
```

Edit `config/profile.yaml` to describe yourself: skills, projects, keywords, excluded seniority, blocked regions.

## Two backends

| Backend | Flag | Needs | Cost | Runs where |
|---|---|---|---|---|
| **Claude Code** (default) | `--backend claude-code` | [Claude Code](https://claude.com/claude-code) CLI, signed in once with `/login` | Included in your Claude subscription | Your machine |
| **Claude API** | `--backend api` | `ANTHROPIC_API_KEY` (or `ant auth login`) | Pay per token | Anywhere, incl. CI |

Both return the same validated `Assessment` schema (JSON Schema from the Pydantic model), so the rest of the pipeline does not care which one ran. The Claude Code backend runs `claude -p` with no tools and no saved session: a pure text task.

```bash
python -m radar.main --open                 # Claude Code backend, opens the report
python -m radar.main --backend api          # Claude API backend
```

## Daily automation

**Free, local (Windows):** register a scheduled task that runs every morning and opens the report.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1 -Time 09:00
```

If the PC is off at that time, the task runs as soon as it is back on. Logs go to `output/run.log`.

**Cloud (GitHub Actions):** `.github/workflows/daily.yml` always runs the tests on push. The daily radar job is opt-in: add the `ANTHROPIC_API_KEY` secret and set the repository variable `RADAR_CLOUD=true`. The report is attached to each run and shown on the run summary page; the SQLite store is kept in the Actions cache.

## Cost

Claude is called only for postings that pass the prefilter (`--max-llm`, default 25 a day) at low effort. Use `--dry-run` to tune the filter for free first.

## Tests

```bash
pytest -q
```

Parsers, filters, report rendering and Claude Code output handling are covered with offline fixtures; no network, sign-in or API key is needed.

## Roadmap

- [ ] More sources (Hacker News "Who is hiring", Upwork-style freelance feeds)
- [ ] Email / Telegram delivery of the daily digest
- [ ] Track applications (applied, replied, interview) in the same SQLite store
- [ ] Small web UI to browse history

## License

MIT
