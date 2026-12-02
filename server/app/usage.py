# Model kullanımının günlük kaydı ve Claude'un tahmini harcaması (model_usage tablosu).
#   DATABASE_URL varsa: Neon (Postgres). Yoksa: usage.db adlı SQLite dosyası.
# Bu ayın özeti (server/ klasöründe):  uv run python -m app.usage
# Yayındaki kaydı görmek için DATABASE_URL verilerek çalıştırılır (bkz. docs/DEPLOY.md).

import logging
import sqlite3
import threading
from datetime import datetime, timezone

import psycopg

from app.config import settings

logger = logging.getLogger("agent")

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS model_usage (
    day TEXT NOT NULL,
    provider TEXT NOT NULL,
    calls INTEGER NOT NULL,
    input_tokens BIGINT NOT NULL,
    output_tokens BIGINT NOT NULL,
    cache_read BIGINT NOT NULL,
    cache_write BIGINT NOT NULL,
    cost_usd DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (day, provider)
)
"""

# 1M token başına fiyat ($): girdi, çıktı. Önbellekten okuma girdinin 0,1 katı, önbelleğe yazma 1,25 katı.
CLAUDE_PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
# Haiku 5.5'te 100K token'ı aşan istekler 5 kat fiyatlanır.
LONG_PROMPT_TOKENS = 100_000
LONG_PROMPT_FACTOR = 5
# Aylık bütçenin bu oranı geçilince logda uyarı yazılır.
WARN_AT = 0.8


def claude_cost(model, input_tokens, output_tokens, cache_read, cache_write) -> float:
    prices = CLAUDE_PRICES.get(model)
    if prices is None:
        return 0.0
    input_price, output_price = prices
    plain = input_tokens - cache_read - cache_write
    cost = (
        plain * input_price + cache_read * input_price * 0.1 + cache_write * input_price * 1.25 + output_tokens * output_price
    ) / 1_000_000
    if model == "claude-haiku-5-5" and input_tokens > LONG_PROMPT_TOKENS:
        cost *= LONG_PROMPT_FACTOR
    return cost


def using_postgres():
    return settings.database_url is not None


def connect():
    if using_postgres():
        return psycopg.connect(settings.database_url.get_secret_value(), autocommit=True)
    return sqlite3.connect(settings.usage_db)


def run(connection, query, params=()):
    # SQLite parametre yeri olarak "?", Postgres "%s" bekler.
    if using_postgres():
        query = query.replace("?", "%s")
    cursor = connection.cursor()
    cursor.execute(query, params)
    return cursor


def this_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def save(provider, input_tokens, output_tokens, cache_read, cache_write, cost):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    connection = connect()
    try:
        run(connection, CREATE_TABLE)
        run(
            connection,
            "INSERT INTO model_usage VALUES (?, ?, 1, ?, ?, ?, ?, ?) "
            "ON CONFLICT (day, provider) DO UPDATE SET calls = model_usage.calls + 1, "
            "input_tokens = model_usage.input_tokens + excluded.input_tokens, "
            "output_tokens = model_usage.output_tokens + excluded.output_tokens, "
            "cache_read = model_usage.cache_read + excluded.cache_read, "
            "cache_write = model_usage.cache_write + excluded.cache_write, "
            "cost_usd = model_usage.cost_usd + excluded.cost_usd",
            (day, provider, input_tokens, output_tokens, cache_read, cache_write, cost),
        )
        connection.commit()
    finally:
        connection.close()


def month_summary(month=None):
    """Ayın sağlayıcı bazında toplamı: [(sağlayıcı, çağrı, girdi, çıktı, önbellek okuma, önbellek yazma, $)]."""
    connection = connect()
    try:
        run(connection, CREATE_TABLE)
        rows = run(
            connection,
            "SELECT provider, SUM(calls), SUM(input_tokens), SUM(output_tokens), SUM(cache_read), SUM(cache_write), "
            "SUM(cost_usd) FROM model_usage WHERE day LIKE ? GROUP BY provider ORDER BY provider",
            (f"{month or this_month()}-%",),
        ).fetchall()
        connection.commit()
    finally:
        connection.close()
    return rows


def record_now(provider, usage):
    details = usage.get("input_token_details") or {}
    numbers = (
        usage.get("input_tokens") or 0,
        usage.get("output_tokens") or 0,
        details.get("cache_read") or 0,
        details.get("cache_creation") or 0,
    )
    cost = claude_cost(settings.anthropic_model, *numbers) if provider == "claude" else 0.0
    save(provider, *numbers, cost)
    if cost:
        spent = sum(row[6] for row in month_summary() if row[0] == "claude")
        if spent >= settings.claude_monthly_budget_usd * WARN_AT:
            logger.warning("claude spending this month: ~$%.2f of $%.2f", spent, settings.claude_monthly_budget_usd)


def record(provider, usage):
    # Kayıt cevabı geciktirmesin diye arka planda yazılır; hata verirse sohbet etkilenmez.
    def work():
        try:
            record_now(provider, usage)
        except Exception as error:
            logger.warning("usage record failed (%s)", type(error).__name__)

    threading.Thread(target=work, daemon=True).start()


if __name__ == "__main__":
    print(f"Ay: {this_month()}  ·  veritabanı: {'Neon (DATABASE_URL)' if using_postgres() else settings.usage_db}")
    total = 0.0
    for provider, calls, inp, out, read, write, cost in month_summary():
        total += cost
        print(f"{provider:<11} çağrı={calls:<6} girdi={inp:<10} çıktı={out:<9} önbellek okuma={read:<10} yazma={write:<9} ~${cost:.4f}")
    print(f"Claude tahmini harcama: ~${total:.4f} / ${settings.claude_monthly_budget_usd:.2f}")
