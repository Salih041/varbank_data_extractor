# Ayarlar server/.env dosyasından (veya ortam değişkenlerinden) okunur.

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: ayar hatalıysa hata mesajı anahtarların değerini göstermesin.
    # env_ignore_empty: "DATABASE_URL=" gibi boş bırakılan değer, hiç yazılmamış gibi varsayılanı alır.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True, env_ignore_empty=True)

    # SecretStr: yazdırılınca anahtar yerine '**********' görünür.
    tavily_api_key: SecretStr

    # Sağlayıcılar bu sırayla denenir; anahtarı girilmemiş olan atlanır.
    # Varsayılan bilerek Claude'u içermez: yerelde yanlışlıkla Claude kredisi harcanmasın.
    # Yayında (Cloud Run) PROVIDER_ORDER=claude,cloudflare,groq verilir.
    provider_order: str = "cloudflare,groq"

    groq_api_key: SecretStr | None = None
    # İsteğe bağlı: NCBI anahtarıyla ClinVar sorguları saniyede 3 yerine 10 isteğe çıkar.
    ncbi_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    anthropic_effort: str = "medium"
    cloudflare_account_id: str = ""
    cloudflare_api_token: SecretStr | None = None
    cloudflare_model: str = "@cf/openai/gpt-oss-120b"

    # AI sohbetini kullanmak için eklentinin göndermesi gereken ortak anahtar.
    # 12 karakterden kısaysa sunucu açılmaz (deneme yanılmayla bulunmasın).
    access_key: SecretStr = Field(min_length=12)
    groq_model: str = "openai/gpt-oss-120b"
    # Modele bir çağrıda gönderilecek geçmişin üst sınırı (token). Groq'un ücretsiz planı dakikada
    # 8.000 token'a izin veriyor ve bir agent turu modeli birkaç kez çağırabiliyor; bu yüzden düşük.
    # Ücretli plana geçilirse .env'de MAX_HISTORY_TOKENS ile yükseltilebilir.
    max_history_tokens: int = 3000
    # Bağlamı geniş sağlayıcılar daha uzun geçmiş alır. Cloudflare'de her token günlük ücretsiz
    # kotadan düştüğü için orta seviyede tutuldu.
    cloudflare_max_history_tokens: int = 16000
    # Haiku 5.5'te 100K token'ı aşan istek 5 kat fiyatlanıyor; sayım yaklaşık olduğu için pay bırakıldı.
    claude_max_history_tokens: int = 80000
    # Sohbetin geçmişi (son tablo hariç) bu kadar token'ı geçince eski mesajlar özetlenir.
    # Hangisinin kullanılacağına sıradaki ilk sağlayıcı karar verir: Claude öndeyse uzun eşik.
    summary_trigger_tokens: int = 14000
    claude_summary_trigger_tokens: int = 50000
    allowed_origin: str = ""
    # Cloud Run gibi bir ön sunucunun arkasında true olmalı (gerçek IP, X-Forwarded-For'dan okunur).
    trust_proxy_headers: bool = False
    # Yayında konuşmaların saklandığı Postgres adresi (Neon). Boşsa aşağıdaki SQLite dosyası kullanılır.
    database_url: SecretStr | None = None
    # Konuşmaların (thread) saklandığı SQLite dosyası. Testlerde ":memory:" (yalnızca bellek).
    checkpoint_db: str = "checkpoints.db"
    # DATABASE_URL yoksa HPO paketinin saklandığı SQLite dosyası (yerel deneme).
    hpo_db: str = "hpo.db"
    # DATABASE_URL yoksa model kullanım kaydının tutulduğu SQLite dosyası.
    usage_db: str = "usage.db"
    # DATABASE_URL yoksa sohbet hafızasının (chat_memory) tutulduğu SQLite dosyası.
    memory_db: str = "memory.db"
    # Sohbet hafızası açık mı. false: hiçbir şey yazılmaz ve okunmaz (önce/sonra ölçümü ve acil kapatma için).
    memory_enabled: bool = True
    # Varbank bilgi kaynağının (varbank_docs_search) metinlerini vektöre çeviren yerel model.
    # Değiştirilirse vektörler bir sonraki açılışta kendiliğinden yeniden oluşturulur.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # Modelin indirildiği klasör. Boşsa fastembed'in varsayılanı; Docker imajında model önceden /app/models'e indirilir.
    embedding_cache_dir: str = ""
    # Claude için aylık bütçe ($). Tahmini harcama bunun %80'ini geçince logda uyarı yazılır.
    claude_monthly_budget_usd: float = 40.0


settings = Settings()
