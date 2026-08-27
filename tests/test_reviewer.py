"""
test_reviewer.py
---
Unit tests for the orchestration layer in reviewer.py.

These need no Spark session and no API credentials, so they run in milliseconds
and are safe in CI. Nothing here makes a network call.

The most important thing these tests protect is agreement between the Python
orchestrator and the review-loop skill about *what gets reviewed*. If discovery
or fixture classification drifts apart, the two paths silently disagree, and a
file could be treated as production by one and as a protected fixture by the
other.
"""

import reviewer


# -- Discovery -----------------------------------------------------------------

def test_discovery_finds_expected_files():
    rels = {t.rel for t in reviewer.discover()}

    assert "sample_Query.sql" in rels
    assert "models/staging/stg_orders.sql" in rels
    assert "jobs/customer_order_summary.py" in rels
    assert "tests/pyspark/sample_bad_job.py" in rels


def test_discovery_order_is_sql_then_dbt_then_pyspark():
    # Fixed order keeps reports comparable between runs.
    skills = [t.skill for t in reviewer.discover()]
    assert skills == sorted(
        skills,
        key=lambda s: ["sql-review", "dbt-review", "pyspark-review"].index(s),
    )


def test_discovery_excludes_infrastructure_files():
    rels = {t.rel for t in reviewer.discover()}

    for excluded in (
        "conftest.py",
        "app.py",
        "config.py",
        "prompts.py",
        "reviewer.py",
        "jobs/__init__.py",
    ):
        assert excluded not in rels, f"{excluded} should not be reviewed"


def test_discovery_excludes_test_harness_files():
    # test_*.py files are the harness, not subjects of review.
    rels = {t.rel for t in reviewer.discover()}
    assert not any(r.split("/")[-1].startswith("test_") for r in rels)


def test_root_sql_scope_excludes_dbt_models():
    rels = {t.rel for t in reviewer.discover("sql")}
    assert "sample_Query.sql" in rels
    assert not any(r.startswith("models/") for r in rels)


def test_dbt_scope_only_returns_models():
    targets = reviewer.discover("dbt")
    assert targets
    assert all(t.rel.startswith("models/") for t in targets)
    assert all(t.skill == "dbt-review" for t in targets)


def test_pyspark_scope_covers_jobs_and_sample_fixtures():
    rels = {t.rel for t in reviewer.discover("pyspark")}
    assert "jobs/customer_order_summary.py" in rels
    assert "tests/pyspark/sample_bad_job.py" in rels


def test_unknown_scope_yields_nothing():
    assert reviewer.discover("nonsense") == []


# -- Fixture classification ----------------------------------------------------

def test_named_fixtures_are_flagged():
    by_rel = {t.rel: t for t in reviewer.discover()}

    for rel in reviewer.NAMED_FIXTURES:
        assert by_rel[rel].is_fixture, f"{rel} must be flagged as a fixture"


def test_production_job_is_not_flagged_as_fixture():
    by_rel = {t.rel: t for t in reviewer.discover()}
    assert not by_rel["jobs/customer_order_summary.py"].is_fixture


def test_sample_prefix_pattern_is_a_fixture():
    # Any tests/pyspark/sample_*.py counts, whether or not it is named
    # explicitly — matching the skill's rule.
    assert reviewer._is_fixture("tests/pyspark/sample_anything.py")
    assert not reviewer._is_fixture("tests/pyspark/test_anything.py")
    assert not reviewer._is_fixture("jobs/anything.py")


# -- Companion YAML ------------------------------------------------------------

def test_dbt_model_finds_companion_yaml():
    target = reviewer.discover("dbt")[0]
    assert target.companion is not None
    assert target.companion.name == "schema.yml"


def test_non_dbt_targets_have_no_companion():
    for target in reviewer.discover("pyspark"):
        assert target.companion is None


# -- Message construction ------------------------------------------------------

def test_fixture_message_carries_the_fixture_notice():
    target = next(t for t in reviewer.discover() if t.is_fixture)
    message = reviewer.build_user_message(target)

    assert "FIXTURE" in message
    assert "intentional defects" in message


def test_production_message_has_no_fixture_notice():
    target = next(t for t in reviewer.discover() if not t.is_fixture)
    assert "FIXTURE" not in reviewer.build_user_message(target)


def test_message_includes_the_file_contents():
    target = next(t for t in reviewer.discover() if t.rel == "sample_Query.sql")
    message = reviewer.build_user_message(target)

    assert target.path.read_text(encoding="utf-8").strip() in message
    assert target.rel in message


def test_dbt_message_includes_companion_yaml_contents():
    target = reviewer.discover("dbt")[0]
    message = reviewer.build_user_message(target)

    assert "schema.yml" in message
    assert target.companion.read_text(encoding="utf-8").strip() in message


# -- Request construction ------------------------------------------------------

def test_request_uses_expected_model_and_settings():
    target = reviewer.discover("sql")[0]
    request = reviewer.build_request(target, "SKILL TEXT", "high")

    assert request["model"] == reviewer.MODEL
    assert request["max_tokens"] == reviewer.MAX_TOKENS
    assert request["thinking"] == {"type": "adaptive"}
    assert request["output_config"] == {"effort": "high"}


def test_request_caches_the_skill_prefix():
    # Skill text is large and identical across files of the same type; without
    # a cache breakpoint every file re-pays for the whole prefix.
    target = reviewer.discover("sql")[0]
    request = reviewer.build_request(target, "SKILL TEXT", "high")

    assert request["system"][0]["text"] == "SKILL TEXT"
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_request_effort_is_passed_through():
    target = reviewer.discover("sql")[0]
    request = reviewer.build_request(target, "SKILL TEXT", "max")
    assert request["output_config"]["effort"] == "max"


# -- Skill loading -------------------------------------------------------------

def test_every_routed_skill_definition_exists():
    # A missing skill file would fail at request time; catch it here instead.
    for skill in {t.skill for t in reviewer.discover()}:
        assert reviewer.load_skill(skill).strip()


def test_missing_skill_raises():
    import pytest

    with pytest.raises(FileNotFoundError):
        reviewer.load_skill("no-such-skill")


# -- Credential preflight ------------------------------------------------------

def test_credentials_detected_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert reviewer.credentials_available()


def test_no_credentials_detected_when_env_and_profile_absent(monkeypatch, tmp_path):
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_IDENTITY_TOKEN",
        "ANTHROPIC_IDENTITY_TOKEN_FILE",
    ):
        monkeypatch.delenv(name, raising=False)

    # Point HOME at an empty directory so no on-disk profile is found.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    assert not reviewer.credentials_available()
