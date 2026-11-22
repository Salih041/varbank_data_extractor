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

  // AI'ya gönderim. Groq'un ücretsiz planı dakikada 8.000 token'a izin veriyor:
  // varsayılan ~3.000 token, üst sınır ~4.500 token. Sunucu (schemas.py) eski sürümler
  // bozulmasın diye hâlâ 120.000 karaktere kadar kabul ediyor.
  DEFAULT_MAX_ATTACHMENT_CHARS: 12_000,
  MIN_MAX_ATTACHMENT_CHARS: 2_000,
  HARD_MAX_ATTACHMENT_CHARS: 16_000,
  MAX_USER_MESSAGE_CHARS: 8_000,

  // Depolama
  MAX_CONVERSATIONS: 50,
});

export function clampAttachmentChars(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return LIMITS.DEFAULT_MAX_ATTACHMENT_CHARS;
  return Math.min(LIMITS.HARD_MAX_ATTACHMENT_CHARS, Math.max(LIMITS.MIN_MAX_ATTACHMENT_CHARS, Math.round(n)));
}
