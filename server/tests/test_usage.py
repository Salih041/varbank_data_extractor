import pytest

from app import usage
from app.config import settings


@pytest.fixture
def usage_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "usage_db", str(tmp_path / "usage.db"))
    monkeypatch.setattr(settings, "database_url", None)


def test_claude_cost_uses_cache_prices():
    # 10K önbelleğe yazma + 1K çıktı (Haiku): 10000*0.125 + 1000*0.5 = 1750 / 1M
    assert usage.claude_cost("claude-haiku-5-5", 10_000, 1_000, 0, 10_000) == pytest.approx(0.00175)
    # 10K önbellekten okuma: 10000*0.01 / 1M
    assert usage.claude_cost("claude-haiku-5-5", 10_000, 0, 10_000, 0) == pytest.approx(0.0001)


def test_long_haiku_prompt_costs_five_times_more():
    normal = usage.claude_cost("claude-haiku-5-5", 100_000, 0, 0, 0)
    long = usage.claude_cost("claude-haiku-5-5", 100_001, 0, 0, 0)
    assert long == pytest.approx(normal * 5, rel=1e-3)


def test_usage_is_summed_per_day_and_provider(usage_db):
    tokens = {"input_tokens": 10_000, "output_tokens": 1_000, "input_token_details": {"cache_creation": 10_000}}
    usage.record_now("claude", tokens)
    usage.record_now("claude", tokens)
    usage.record_now("cloudflare", {"input_tokens": 5_000, "output_tokens": 500})

    rows = {row[0]: row for row in usage.month_summary()}
    assert rows["claude"][1:4] == (2, 20_000, 2_000)
    assert rows["claude"][6] == pytest.approx(0.0035)
    assert rows["cloudflare"][1] == 1 and rows["cloudflare"][6] == 0


def test_warning_near_the_monthly_budget(usage_db, monkeypatch, caplog):
    monkeypatch.setattr(settings, "claude_monthly_budget_usd", 0.001)
    usage.record_now("claude", {"input_tokens": 10_000, "output_tokens": 1_000, "input_token_details": {"cache_creation": 10_000}})
    assert "claude spending this month" in caplog.text
