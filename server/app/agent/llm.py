# Model sağlayıcıları: hangileri kullanılabilir, hangi sırayla, nasıl kurulur.

from langchain_anthropic import ChatAnthropic
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.config import Settings, settings

KNOWN_PROVIDERS = ("claude", "cloudflare", "groq")


def has_key(secret: SecretStr | None) -> bool:
    # .env'de "GROQ_API_KEY=" gibi boş bırakılan anahtar, hiç yokmuş gibi sayılır.
    return secret is not None and secret.get_secret_value().strip() != ""


def is_configured(name: str, s: Settings) -> bool:
    if name == "claude":
        return has_key(s.anthropic_api_key)
    if name == "cloudflare":
        return s.cloudflare_account_id.strip() != "" and has_key(s.cloudflare_api_token)
    return has_key(s.groq_api_key)


def build_groq(s: Settings):
    return ChatGroq(
        model=s.groq_model,
        api_key=s.groq_api_key,
        temperature=0.3,
        max_tokens=2048,
        timeout=60,
        # Groq "dakikalık sınır doldu" derse kütüphane sessizce bekleyip tekrar dener; bu bekleme
        # kullanıcıya hiçbir şey göstermeden uzayabilir. En fazla bir kez denenir.
        max_retries=1,
    )


def build_claude(s: Settings):
    # temperature verilmez: Claude Haiku 5.5 varsayılan dışı değeri 400 hatasıyla reddediyor.
    # Model varsayılan olarak "düşünür" ve düşünme token'ları max_tokens'a dahildir; bu yüzden
    # Groq'takinden yüksek.
    return ChatAnthropic(
        model=s.anthropic_model,
        api_key=s.anthropic_api_key,
        max_tokens=4096,
        timeout=60,
        max_retries=1,
        # Ne kadar düşüneceği: low / medium / high. Düşünme token'ları çıktı olarak faturalanır.
        effort=s.anthropic_effort,
        # Prompt caching: istek sonuna "buraya kadarını önbelleğe al" işareti konur. Sonraki istekte
        # aynı başlangıç (sistem prompt'u, tablo, eski mesajlar) normal fiyatın ~%10'una okunur.
        model_kwargs={"cache_control": {"type": "ephemeral"}},
    )


class CloudflareChat(ChatOpenAI):
    # Cloudflare Workers AI, OpenAI'ın sohbet API'siyle aynı biçimde çalışan bir adres sunuyor;
    # bu yüzden LangChain'in OpenAI sınıfı yalnızca adresi değiştirilerek kullanılıyor.
    # Tek fark: araç çağıran asistan mesajında LangChain content=None gönderiyor, Cloudflare ise
    # bunu 400 hatasıyla reddediyor ve boş metin istiyor.
    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        for message in payload.get("messages", []):
            if message.get("content") is None:
                message["content"] = ""
        return payload


def build_cloudflare(s: Settings):
    return CloudflareChat(
        model=s.cloudflare_model,
        api_key=s.cloudflare_api_token,
        base_url=f"https://api.cloudflare.com/client/v4/accounts/{s.cloudflare_account_id.strip()}/ai/v1",
        temperature=0.3,
        # gpt-oss büyük tablolarda (ör. 250 satırı sayarken) uzun düşünüyor; düşünme de bu sınıra
        # dahil. 2048'de düşünme bitmeden sınır doluyor ve cevap boş kalıyordu.
        max_tokens=4096,
        timeout=90,
        max_retries=1,
        # Akışlı cevapta da token sayıları gelsin (loglamak için).
        stream_usage=True,
    )


BUILDERS = {"claude": build_claude, "cloudflare": build_cloudflare, "groq": build_groq}


def provider_names(s: Settings = settings) -> list[str]:
    # PROVIDER_ORDER'daki sağlayıcılardan kullanılabilir olanlar, sırasıyla.
    names = []
    for part in s.provider_order.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in KNOWN_PROVIDERS:
            raise ValueError(f"PROVIDER_ORDER içinde bilinmeyen sağlayıcı: {name}")
        if name not in names and is_configured(name, s):
            names.append(name)
    if not names:
        raise ValueError("Kullanılabilir model sağlayıcısı yok: PROVIDER_ORDER ve API anahtarlarını kontrol edin.")
    return names


def build(name: str, s: Settings = settings):
    return BUILDERS[name](s)


def summary_trigger(name: str, s: Settings = settings) -> int:
    # Özetleme eşiği asıl (ilk) sağlayıcıya göre seçilir; Claude diğerlerine göre kısıtlanmaz.
    if name == "claude":
        return s.claude_summary_trigger_tokens
    return s.summary_trigger_tokens


def history_limit(name: str, s: Settings = settings) -> int:
    # Modele bir çağrıda gönderilecek geçmişin üst sınırı (token).
    if name == "claude":
        return s.claude_max_history_tokens
    if name == "cloudflare":
        return s.cloudflare_max_history_tokens
    return s.max_history_tokens
