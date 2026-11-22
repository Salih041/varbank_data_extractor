// HPO paketini sunucudan indirir, chrome.storage.local'da saklar ve hesap için hazırlar.
// Paket büyük olduğu için iki ayrı anahtarda tutulur: bilgisi (küçük) ve kendisi (büyük).
// Böylece "hangi sürüm var?" sorusu için büyük paket okunmaz.

import { AGENT_BASE_URL } from '../../shared/config.js';
import { prepareData } from '../../shared/hpo/match.js';

const META_KEY = 'hpoMeta'; // { version, createdAt, sizeBytes, downloadedAt }
const PACKAGE_KEY = 'hpoPackage';

// Hazırlanmış veri panel açık kaldığı sürece bellekte tutulur (hazırlamak ~0,3 sn sürüyor).
let prepared = { version: null, data: null };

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

function isValidPackage(pkg) {
  if (!pkg || typeof pkg !== 'object') return false;
  if (typeof pkg.version !== 'string' || pkg.version === '') return false;
  for (const key of ['terms', 'genes', 'ic', 'altIds']) {
    if (!pkg[key] || typeof pkg[key] !== 'object') return false;
  }
  return true;
}

// Tarayıcıdaki paketin bilgisi. Paket yoksa null.
export async function getLocalInfo() {
  const stored = await chrome.storage.local.get(META_KEY);
  return stored[META_KEY] || null;
}

// Sunucudaki paketin bilgisi. Sunucuda paket yoksa null.
export async function getRemoteInfo() {
  try {
    return await getJson('/hpo/version');
  } catch (error) {
    if (error.message === 'NO_PACKAGE') return null;
    throw error;
  }
}

// Tarayıcıdaki ve sunucudaki sürümü karşılaştırır.
export async function checkForUpdate() {
  const local = await getLocalInfo();
  const remote = await getRemoteInfo();
  const updateAvailable = remote !== null && (local === null || local.version !== remote.version);
  return { local, remote, updateAvailable };
}

// Paketi indirip saklar. Yeni bilgiyi döndürür.
export async function downloadPackage() {
  const pkg = await getJson('/hpo/package');
  if (!isValidPackage(pkg)) throw new Error('BAD_RESPONSE');

  const remote = await getRemoteInfo();
  const meta = {
    version: pkg.version,
    createdAt: remote && remote.version === pkg.version ? remote.createdAt : null,
    sizeBytes: remote && remote.version === pkg.version ? remote.sizeBytes : null,
    downloadedAt: new Date().toISOString(),
  };
  await chrome.storage.local.set({ [PACKAGE_KEY]: pkg, [META_KEY]: meta });
  prepared = { version: null, data: null };
  return meta;
}

// Hesap için hazır veri (match.js'in prepareData sonucu). Paket indirilmemişse null.
export async function loadData() {
  const meta = await getLocalInfo();
  if (meta === null) return null;
  if (prepared.version === meta.version) return prepared.data;

  const stored = await chrome.storage.local.get(PACKAGE_KEY);
  const pkg = stored[PACKAGE_KEY];
  if (!isValidPackage(pkg)) return null;

  prepared = { version: pkg.version, data: prepareData(pkg) };
  return prepared.data;
}

export async function deletePackage() {
  await chrome.storage.local.remove([PACKAGE_KEY, META_KEY]);
  prepared = { version: null, data: null };
}
