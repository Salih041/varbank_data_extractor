// Tüm sayısal sınırlar tek yerde.

export const LIMITS = Object.freeze({
  // Çıkarma
  MAX_EXTRACT_ROWS: 1000,
  MAX_CELL_CHARS: 500,
  MAX_COLUMNS: 100,
  MAX_HEADER_CHARS: 80,

  // HPO filtresi: Varbank'ın sayfa boyutu kutusundaki en büyük seçenek 10000
  MAX_HPO_ROWS: 10_000,
  MAX_HPO_TERMS: 100,

  // AI'ya gönderim. Sunucu önce Claude'u (1M token bağlam) kullanıyor; filtrelenmiş 200-300
  // satırlık bir tablo ~60.000 karakter. Sunucu (schemas.py) en fazla 120.000 kabul ediyor.
  // Yedek sağlayıcı Groq'a giderken tabloyu sunucu kendisi kısaltır.
  DEFAULT_MAX_ATTACHMENT_CHARS: 60_000,
  MIN_MAX_ATTACHMENT_CHARS: 2_000,
  HARD_MAX_ATTACHMENT_CHARS: 120_000,
  MAX_USER_MESSAGE_CHARS: 8_000,

  // Depolama
  MAX_CONVERSATIONS: 50,
  // Sunucu, son mesajı bu kadar günden eski sohbetleri siler (server/app/retention.py ile aynı).
  SERVER_HISTORY_DAYS: 7,
});

export function clampAttachmentChars(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return LIMITS.DEFAULT_MAX_ATTACHMENT_CHARS;
  return Math.min(LIMITS.HARD_MAX_ATTACHMENT_CHARS, Math.max(LIMITS.MIN_MAX_ATTACHMENT_CHARS, Math.round(n)));
}
