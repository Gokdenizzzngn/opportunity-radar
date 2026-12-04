"""LLM scoring: Claude rates each job against the candidate profile and drafts a pitch.

Two interchangeable backends:
- "claude-code": runs the local Claude Code CLI (`claude -p`), using your Claude
  subscription. No API key, no per-call billing; runs on your own machine.
- "api": calls the Claude API with the Anthropic SDK. Needs ANTHROPIC_API_KEY;
  required for cloud runs such as GitHub Actions.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .sources import Job

API_MODEL = "claude-opus-5-5"

SYSTEM = """You are a pragmatic career advisor for a junior developer.
Judge fit honestly: a junior applying to a senior-only role wastes time, so say so.
Write the pitch in English, in the candidate's voice, 90-130 words, concrete and specific
to the posting, referencing at most two of the candidate's real projects. Never invent
experience the profile does not contain."""


class Assessment(BaseModel):
    fit_score: int = Field(description="0-100 overall fit for THIS candidate")
    seniority: Literal["junior", "mid", "senior", "unclear"]
    verdict: Literal["apply", "maybe", "skip"]
    matching_skills: list[str]
    missing_skills: list[str]
    reason: str = Field(description="One or two sentences explaining the score")
    pitch: str = Field(description="Short cover note / proposal draft; empty if verdict is skip")


class BackendError(RuntimeError):
    """The backend cannot work at all (not signed in, CLI missing); stop the run."""


def _profile_text(profile: dict) -> str:
    projects = "\n".join(f"- {p}" for p in profile.get("projects", []))
    return (
        f"Name: {profile.get('name')}\n"
        f"Summary: {profile.get('summary')}\n"
        f"Skills: {', '.join(profile.get('skills', []))}\n"
        f"Learning: {', '.join(profile.get('learning', []))}\n"
        f"Projects:\n{projects}\n"
        f"Preferences: {profile.get('preferences', '')}"
    )


def build_prompt(job: Job, profile: dict) -> str:
    return (
        f"<candidate>\n{_profile_text(profile)}\n</candidate>\n\n"
        f"<job>\nTitle: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n"
        f"Salary: {job.salary or 'n/a'}\nTags: {', '.join(job.tags)}\n"
        f"Description: {job.description}\n</job>\n\n"
        "Assess the fit and draft the pitch."
    )


# ---------------------------------------------------------------- Claude Code CLI

class ClaudeCodeScorer:
    def __init__(self, timeout: int = 300):
        self.exe = shutil.which("claude")
        if not self.exe:
            raise BackendError("Claude Code CLI ('claude') not found on PATH. Install it or use --backend api.")
        self.timeout = timeout
        self.schema = json.dumps(Assessment.model_json_schema())

    def command(self) -> list[str]:
        return [
            self.exe, "-p",
            "--output-format", "json",
            "--json-schema", self.schema,
            "--system-prompt", SYSTEM,
            "--tools", "",                 # pure text task: no file or shell access
            "--effort", "low",
            "--no-session-persistence",    # keep these runs out of your session history
        ]

    def assess(self, job: Job, profile: dict) -> Assessment | None:
        proc = subprocess.run(
            self.command(), input=build_prompt(job, profile),
            capture_output=True, text=True, encoding="utf-8", timeout=self.timeout,
        )
        return parse_cli_output(proc.stdout, proc.stderr)


def parse_cli_output(stdout: str, stderr: str = "") -> Assessment | None:
    """Turn `claude -p --output-format json` output into an Assessment."""
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        raise BackendError(f"Unexpected Claude Code output: {(stdout or stderr)[:300]}") from None

    if data.get("is_error"):
        if data.get("api_error") in ("no_credential", "authentication_error") or "login" in str(data.get("result", "")).lower():
            raise BackendError("Claude Code is not signed in. Run `claude` in a terminal and use /login once.")
        if data.get("stop_reason") == "refusal":
            return None
        raise RuntimeError(f"Claude Code error: {data.get('api_error') or data.get('result')}")

    payload = data.get("structured_output")
    if payload is None:  # fall back to JSON inside the text result
        payload = data.get("result", "")
    try:
        if isinstance(payload, str):
            return Assessment.model_validate_json(payload)
        return Assessment.model_validate(payload)
    except ValidationError as exc:
        raise RuntimeError(f"Claude Code returned an invalid assessment: {exc.errors()[:1]}") from None


# ---------------------------------------------------------------- Claude API

class ApiScorer:
    def __init__(self):
        import anthropic  # imported lazily so the CLI backend works without API setup
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()

    def assess(self, job: Job, profile: dict) -> Assessment | None:
        try:
            response = self.client.messages.parse(
                model=API_MODEL,
                max_tokens=4000,
                system=SYSTEM,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": build_prompt(job, profile)}],
                output_format=Assessment,
            )
        except self.anthropic.AuthenticationError as exc:
            raise BackendError(f"Claude API authentication failed: {exc}") from None
        if response.stop_reason == "refusal":
            return None
        return response.parsed_output


def make_scorer(backend: str):
    if backend == "claude-code":
        return ClaudeCodeScorer()
    if backend == "api":
        return ApiScorer()
    raise ValueError(f"Unknown backend: {backend}")
