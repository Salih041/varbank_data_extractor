# Hataları eklentinin anlayacağı kısa kodlara çevirir ve "başka sağlayıcı denensin mi?" kararını verir.
# Hatanın kendi mesajı asla dışarı verilmez: içinde anahtar veya kullanıcı verisi olabilir.

import anthropic
import groq
import openai
from langgraph.errors import GraphRecursionError

# Üç sağlayıcının kütüphanesi de aynı yapıda hata sınıfları kullanıyor (Cloudflare'e openai ile bağlanıyoruz).
STATUS_ERRORS = (anthropic.APIStatusError, groq.APIStatusError, openai.APIStatusError)
# Zaman aşımı da bu sınıfların alt türü.
CONNECTION_ERRORS = (anthropic.APIConnectionError, groq.APIConnectionError, openai.APIConnectionError)

# Bu durumlarda sağlayıcı bir süre denenmez (saniye).
KEY_OR_CREDIT_COOLDOWN = 15 * 60  # anahtar geçersiz, izin yok ya da kredi bitti
RATE_LIMIT_COOLDOWN = 60  # sağlayıcı kaç saniye bekleneceğini söylemediyse


def status_of(error: Exception) -> int | None:
    return error.status_code if isinstance(error, STATUS_ERRORS) else None


# Kredi bitince ya da aylık harcama sınırına gelinince Anthropic 402 yerine 400 de dönebiliyor
# ("Your credit balance is too low..."). Bu durumda mesaja bakılarak ayırt edilir; mesaj loglanmaz.
CREDIT_HINTS = ("credit balance", "usage limit", "spend limit")


def is_credit_error(error: Exception) -> bool:
    if status_of(error) == 402:
        return True
    return status_of(error) == 400 and any(hint in str(error).lower() for hint in CREDIT_HINTS)


def should_fall_back(error: Exception) -> bool:
    # Sorun sağlayıcıdaysa sıradaki denenir. 400 gibi bizim isteğimizden kaynaklanan hatalar
    # başka sağlayıcıda da tekrarlanacağı için doğrudan kullanıcıya gösterilir.
    if isinstance(error, CONNECTION_ERRORS) or is_credit_error(error):
        return True
    status = status_of(error)
    if status is None:
        return False
    # 401 anahtar geçersiz, 402 kredi bitti, 403 izin yok, 404 model bulunamadı,
    # 408 zaman aşımı, 413 istek bu sağlayıcı için çok büyük, 429 kota, 5xx sağlayıcı hatası
    return status in (401, 402, 403, 404, 408, 413, 429) or status >= 500


def cooldown_seconds(error: Exception) -> int:
    # Bu hatadan sonra sağlayıcı kaç saniye atlanmalı? 0: hemen yeniden denenebilir.
    status = status_of(error)
    if status in (401, 403) or is_credit_error(error):
        return KEY_OR_CREDIT_COOLDOWN
    if status == 429:
        return retry_after(error) or RATE_LIMIT_COOLDOWN
    return 0


def error_code(error: Exception) -> str:
    status = status_of(error)
    if status == 429:
        return "RATE_LIMIT"  # kota doldu
    if status == 413:
        return "TOO_LARGE"  # istek, sağlayıcının sınırından büyük
    if status == 400:
        return "BAD_RESPONSE"  # ör. model bozuk bir araç çağrısı üretti
    if isinstance(error, GraphRecursionError):
        return "TOO_MANY_STEPS"  # agent adım sınırına takıldı
    return "SERVER"


def retry_after(error: Exception) -> int | None:
    # Kota hatasında sağlayıcı "şu kadar saniye sonra tekrar dene" bilgisini verebilir.
    if status_of(error) != 429:
        return None
    try:
        seconds = float(error.response.headers.get("retry-after", ""))
    except ValueError:
        return None
    return max(1, min(120, round(seconds)))
