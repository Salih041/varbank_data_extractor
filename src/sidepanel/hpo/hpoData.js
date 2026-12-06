// HPO paketlerini sunucudan indirir, chrome.storage.local'da saklar ve hesap için hazırlar.
// İki paket var: gen düzeyi (HPO sekmesi) ve hastalık düzeyi (Disease sekmesi). İkisi de aynı
// kodla yönetilir; adresleri, saklama anahtarları ve hazırlama fonksiyonları farklıdır.
// Paket büyük olduğu için iki ayrı anahtarda tutulur: bilgisi (küçük) ve kendisi (büyük).
// Böylece "hangi sürüm var?" sorusu için büyük paket okunmaz.

import { AGENT_BASE_URL } from '../../shared/config.js';
import { prepareData } from '../../shared/hpo/match.js';

async function getJson(path) {
  let response;
  try {
    response = await fetch(AGENT_BASE_URL + path);
  } catch {
    throw new Error('NETWORK');
  }
  if (response.status === 404) throw new Error('NO_PACKAGE');
  if (response.status === 429) throw new Error('RATE_LIMIT');
  if (!response.ok) throw new Error('SERVER');
  try {
    return await response.json();
  } catch {
    throw new Error('BAD_RESPONSE');
  }
}

// path: sunucudaki adreslerin başı ("/hpo" -> /hpo/version ve /hpo/package)
// keys: pakette bulunması gereken nesneler; prepare: paketi hesap için hazırlayan fonksiyon
export function createPackageStore({ path, metaKey, packageKey, keys, prepare }) {
  // Hazırlanmış veri panel açık kaldığı sürece bellekte tutulur (hazırlamak ~0,3 sn sürüyor).
  let prepared = { version: null, data: null };

  function isValidPackage(pkg) {
    if (!pkg || typeof pkg !== 'object') return false;
    if (typeof pkg.version !== 'string' || pkg.version === '') return false;
    for (const key of keys) {
      if (!pkg[key] || typeof pkg[key] !== 'object') return false;
    }
    return true;
  }

  // Tarayıcıdaki paketin bilgisi. Paket yoksa null.
  async function getLocalInfo() {
    const stored = await chrome.storage.local.get(metaKey);
    return stored[metaKey] || null;
  }

  // Sunucudaki paketin bilgisi. Sunucuda paket yoksa null.
  async function getRemoteInfo() {
    try {
      return await getJson(path + '/version');
    } catch (error) {
      if (error.message === 'NO_PACKAGE') return null;
      throw error;
    }
  }

  // Tarayıcıdaki ve sunucudaki sürümü karşılaştırır.
  async function checkForUpdate() {
    const local = await getLocalInfo();
    const remote = await getRemoteInfo();
    const updateAvailable = remote !== null && (local === null || local.version !== remote.version);
    return { local, remote, updateAvailable };
  }

  // Paketi indirip saklar. Yeni bilgiyi döndürür.
  async function downloadPackage() {
    const pkg = await getJson(path + '/package');
    if (!isValidPackage(pkg)) throw new Error('BAD_RESPONSE');

    const remote = await getRemoteInfo();
    const meta = {
      version: pkg.version,
      createdAt: remote && remote.version === pkg.version ? remote.createdAt : null,
      sizeBytes: remote && remote.version === pkg.version ? remote.sizeBytes : null,
      downloadedAt: new Date().toISOString(),
    };
    await chrome.storage.local.set({ [packageKey]: pkg, [metaKey]: meta });
    prepared = { version: null, data: null };
    return meta;
  }

  // Hesap için hazır veri. Paket indirilmemişse null.
  async function loadData() {
    const meta = await getLocalInfo();
    if (meta === null) return null;
    if (prepared.version === meta.version) return prepared.data;

    const stored = await chrome.storage.local.get(packageKey);
    const pkg = stored[packageKey];
    if (!isValidPackage(pkg)) return null;

    prepared = { version: pkg.version, data: prepare(pkg) };
    return prepared.data;
  }

  async function deletePackage() {
    await chrome.storage.local.remove([packageKey, metaKey]);
    prepared = { version: null, data: null };
  }

  return { getLocalInfo, getRemoteInfo, checkForUpdate, downloadPackage, loadData, deletePackage };
}

// Gen düzeyi paketi (HPO sekmesi).
export const geneStore = createPackageStore({
  path: '/hpo',
  metaKey: 'hpoMeta', // { version, createdAt, sizeBytes, downloadedAt }
  packageKey: 'hpoPackage',
  keys: ['terms', 'genes', 'ic', 'altIds'],
  prepare: prepareData,
});

export const { getLocalInfo, getRemoteInfo, checkForUpdate, downloadPackage, loadData, deletePackage } = geneStore;
