import json

import pytest

from radar.filters import keyword_score, location_ok, prefilter
from radar.scorer import BackendError, parse_cli_output
from radar.report import to_html, to_markdown
from radar.sources import Job, clean_html, parse_remoteok, parse_remotive, parse_wwr_rss

PROFILE = {
    "keywords": ["python", "java", "junior"],
    "exclude_keywords": ["senior"],
    "min_keyword_score": 2,
    "blocked_locations": ["us only"],
}


def job(title, desc="", loc="", company="Acme"):
    return Job(source="t", id=title, title=title, company=company, url="u", description=desc, location=loc)


def test_clean_html_strips_tags_and_entities():
    assert clean_html("<p>Hello&nbsp;<b>world</b> &amp; co</p>") == "Hello world & co"


def test_parse_remoteok_skips_legal_notice():
    data = [{"legal": "notice"}, {"id": 1, "position": "Dev", "company": "X", "tags": ["Python"],
                                   "salary_min": 50000, "salary_max": 70000}]
    jobs = parse_remoteok(data)
    assert len(jobs) == 1 and jobs[0].tags == ["python"] and jobs[0].salary == "$50,000-70000"


def test_parse_remotive():
    jobs = parse_remotive({"jobs": [{"id": 7, "title": "T", "company_name": "C", "tags": []}]})
    assert jobs[0].key == "remotive:7"


def test_parse_wwr_rss_splits_company():
    xml = """<rss><channel><item><title>Acme: Backend Dev</title>
    <link>https://weworkremotely.com/remote-jobs/acme-backend-dev</link>
    <description>&lt;p&gt;Hi&lt;/p&gt;</description><region>Anywhere</region></item></channel></rss>"""
    j = parse_wwr_rss(xml)[0]
    assert (j.company, j.title, j.id, j.description) == ("Acme", "Backend Dev", "acme-backend-dev", "Hi")


def test_keyword_score_weights_title_and_excludes():
    assert keyword_score(job("Junior Python Dev"), PROFILE) == 6
    assert keyword_score(job("Dev", "we use java"), PROFILE) == 1
    assert keyword_score(job("Senior Python Dev"), PROFILE) == -1
    # whole words only: "python" inside "pythonic" or "java" inside "javascript" do not count
    assert keyword_score(job("Dev", "pythonic javascript"), PROFILE) == 0


def test_location_filter():
    assert not location_ok(job("x", loc="US Only"), PROFILE)
    assert location_ok(job("x", loc="Worldwide"), PROFILE)


def test_prefilter_dedupes_and_ranks():
    jobs = [job("Junior Python Dev"), job("Junior Python Dev"), job("Python Dev"), job("Designer")]
    out = prefilter(jobs, PROFILE, limit=10)
    assert [j.title for j, _ in out] == ["Junior Python Dev", "Python Dev"]


def test_reports_escape_and_order():
    j = {"title": "<x>", "company": "C", "url": "u", "source": "s", "location": ""}
    a = {"fit_score": 80, "seniority": "junior", "verdict": "apply", "matching_skills": [],
         "missing_skills": [], "reason": "r", "pitch": "p"}
    skip = dict(a, verdict="skip", fit_score=10)
    assert "&lt;x&gt;" in to_html([(j, skip), (j, a)], {})
    md = to_markdown([(j, skip), (j, a)], {"remoteok": "boom"})
    assert "**1** worth a look" in md and "boom" in md


ASSESSMENT = {"fit_score": 70, "seniority": "junior", "verdict": "apply", "matching_skills": ["python"],
              "missing_skills": [], "reason": "r", "pitch": "p"}


def test_cli_output_structured():
    out = json.dumps({"is_error": False, "structured_output": ASSESSMENT, "result": ""})
    assert parse_cli_output(out).fit_score == 70


def test_cli_output_json_in_result_text():
    out = json.dumps({"is_error": False, "result": json.dumps(ASSESSMENT)})
    assert parse_cli_output(out).verdict == "apply"


def test_cli_output_not_logged_in_stops_run():
    out = json.dumps({"is_error": True, "api_error": "no_credential", "result": "Not logged in · Please run /login"})
    with pytest.raises(BackendError, match="/login"):
        parse_cli_output(out)


def test_cli_output_refusal_returns_none():
    out = json.dumps({"is_error": True, "stop_reason": "refusal", "result": ""})
    assert parse_cli_output(out) is None


def test_cli_output_garbage():
    with pytest.raises(BackendError):
        parse_cli_output("not json", "boom")
