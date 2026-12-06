import { useCallback, useEffect, useState } from 'react';
import { DEFAULT_SETTINGS, HPO_THRESHOLD_RANGES, textSizeOf } from '../../shared/config.js';
import { clampAttachmentChars } from '../../shared/limits.js';

const KEY = 'settings';

// 2: tablo sınırının varsayılanı 40.000'den 12.000 karaktere indi (Groq ücretsiz planı).
// 3: veri gönderimi varsayılan olarak açık, onay sorusu kapalı.
// 4: tablo sınırının varsayılanı 12.000'den 60.000 karaktere çıktı (sunucu artık Claude kullanıyor).
const SETTINGS_VERSION = 4;
const OLD_DEFAULT_ATTACHMENT_CHARS = 40_000;
const GROQ_DEFAULT_ATTACHMENT_CHARS = 12_000;

// Sayı değilse varsayılan, aralık dışındaysa en yakın sınır.
function clampSetting(name, value) {
  const range = HPO_THRESHOLD_RANGES[name];
  const n = Number(value);
  if (!Number.isFinite(n)) return DEFAULT_SETTINGS[name];
  return Math.min(range.max, Math.max(range.min, n));
}

export function normalize(raw) {
  const r = { ...DEFAULT_SETTINGS, ...(raw && typeof raw === 'object' ? raw : {}) };
  // Eski sürümden kalan eski varsayılan, yeni varsayılana çekilir. Kullanıcının elle seçtiği
  // başka bir değer korunur.
  const version = Number(r.settingsVersion) || 1;
  if (version < 2 && r.maxAttachmentChars === OLD_DEFAULT_ATTACHMENT_CHARS) {
    r.maxAttachmentChars = DEFAULT_SETTINGS.maxAttachmentChars;
  }
  if (version < 4 && r.maxAttachmentChars === GROQ_DEFAULT_ATTACHMENT_CHARS) {
    r.maxAttachmentChars = DEFAULT_SETTINGS.maxAttachmentChars;
  }
  // 3'ten önceki sürümlerde gönderim kapalı ve onay açıktı; yeni varsayılanlara geçilir.
  if (version < 3) {
    r.allowAiData = DEFAULT_SETTINGS.allowAiData;
    r.askEveryTime = DEFAULT_SETTINGS.askEveryTime;
  }
  // Yalnızca bilinen alanlar alınır; eski sürümlerden kalanlar (model, temperature, contextWindow) düşer.
  return {
    settingsVersion: SETTINGS_VERSION,
    maxAttachmentChars: clampAttachmentChars(r.maxAttachmentChars),
    allowAiData: !!r.allowAiData,
    askEveryTime: !!r.askEveryTime,
    excludeIdColumns: !!r.excludeIdColumns,
    saveHistory: !!r.saveHistory,
    textSize: textSizeOf(r.textSize).id,
    hpoMinQuality: clampSetting('hpoMinQuality', r.hpoMinQuality),
    hpoMinIc: clampSetting('hpoMinIc', r.hpoMinIc),
    diseaseMinQuality: clampSetting('diseaseMinQuality', r.diseaseMinQuality),
    diseaseMinIc: clampSetting('diseaseMinIc', r.diseaseMinIc),
  };
}

export function useSettings() {
  const [settings, setSettings] = useState(null);

  useEffect(() => {
    chrome.storage.local.get(KEY).then((r) => setSettings(normalize(r[KEY])));
    const onChange = (changes, area) => {
      if (area === 'local' && changes[KEY]) setSettings(normalize(changes[KEY].newValue));
    };
    chrome.storage.onChanged.addListener(onChange);
    return () => chrome.storage.onChanged.removeListener(onChange);
  }, []);

  const update = useCallback(async (patch) => {
    const current = normalize((await chrome.storage.local.get(KEY))[KEY]);
    const next = normalize({ ...current, ...patch });
    await chrome.storage.local.set({ [KEY]: next });
    setSettings(next);
    return next;
  }, []);

  return [settings, update];
}
