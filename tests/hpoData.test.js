// HPO paketini indirme ve saklama (sahte fetch ve sahte chrome.storage ile).
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  checkForUpdate,
  deletePackage,
  downloadPackage,
  getLocalInfo,
  loadData,
} from '../src/sidepanel/hpo/hpoData.js';

const pkg = (version) => ({
  version,
  phenotypeRoot: 'HP:0000118',
  terms: { 'HP:0000118': ['Phenotypic abnormality', [], []], 'HP:0001250': ['Seizure', ['HP:0000118'], []] },
  altIds: {},
  genes: { 1: ['A', 'ENSG1', [], ['HP:0001250']] },
  ic: { 'HP:0000118': 0, 'HP:0001250': 0 },
});

function fakeStorage() {
  const data = {};
  return {
    data,
    get: async (key) => (key in data ? { [key]: data[key] } : {}),
    set: async (obj) => Object.assign(data, obj),
    remove: async (keys) => keys.forEach((k) => delete data[k]),
  };
}

// Sunucuyu taklit eder: adres -> { status, body }
function fakeServer(routes) {
  return vi.fn(async (url) => {
    const path = new URL(url).pathname;
    const route = routes[path];
    if (!route) throw new TypeError('Failed to fetch');
    return { ok: route.status === 200, status: route.status, json: async () => route.body };
  });
}

const version = (v) => ({ version: v, createdAt: '2026-09-02T00:00:00+00:00', sizeBytes: 123 });

let storage;
beforeEach(async () => {
  storage = fakeStorage();
  vi.stubGlobal('chrome', { storage: { local: storage } });
  await deletePackage();
});

describe('hpoData', () => {
  it('paket yokken: yerel bilgi yok, sunucuda varsa güncelleme var', async () => {
    vi.stubGlobal('fetch', fakeServer({ '/hpo/version': { status: 200, body: version('2026-09-01') } }));
    const result = await checkForUpdate();
    expect(result.local).toBeNull();
    expect(result.remote.version).toBe('2026-09-01');
    expect(result.updateAvailable).toBe(true);
    expect(await loadData()).toBeNull();
  });

  it('sunucuda paket yoksa (404) güncelleme yok', async () => {
    vi.stubGlobal('fetch', fakeServer({ '/hpo/version': { status: 404, body: { detail: 'NO_PACKAGE' } } }));
    expect(await checkForUpdate()).toEqual({ local: null, remote: null, updateAvailable: false });
  });

  it('indirir, iki anahtara saklar ve hesap için hazırlar', async () => {
    vi.stubGlobal('fetch', fakeServer({
      '/hpo/version': { status: 200, body: version('2026-09-01') },
      '/hpo/package': { status: 200, body: pkg('2026-09-01') },
    }));
    const meta = await downloadPackage();
    expect(meta).toMatchObject({ version: '2026-09-01', sizeBytes: 123 });
    expect(storage.data.hpoPackage.version).toBe('2026-09-01');
    expect(await getLocalInfo()).toEqual(meta);

    const data = await loadData();
    expect(data.totalGenes).toBe(1);
    expect(await loadData()).toBe(data); // ikinci seferde bellekten
    expect((await checkForUpdate()).updateAvailable).toBe(false);
  });

  it('sunucuda yeni sürüm çıkınca güncelleme görünür, indirilince yeni veri hazırlanır', async () => {
    vi.stubGlobal('fetch', fakeServer({
      '/hpo/version': { status: 200, body: version('2026-09-01') },
      '/hpo/package': { status: 200, body: pkg('2026-09-01') },
    }));
    await downloadPackage();
    const oldData = await loadData();

    vi.stubGlobal('fetch', fakeServer({
      '/hpo/version': { status: 200, body: version('2026-10-01') },
      '/hpo/package': { status: 200, body: pkg('2026-10-01') },
    }));
    expect((await checkForUpdate()).updateAvailable).toBe(true);
    await downloadPackage();
    const newData = await loadData();
    expect(newData).not.toBe(oldData);
    expect(newData.version).toBe('2026-10-01');
  });

  it('hatalar anlaşılır kodlarla döner, bozuk paket saklanmaz', async () => {
    vi.stubGlobal('fetch', fakeServer({}));
    await expect(downloadPackage()).rejects.toThrow('NETWORK');

    vi.stubGlobal('fetch', fakeServer({ '/hpo/package': { status: 429, body: {} } }));
    await expect(downloadPackage()).rejects.toThrow('RATE_LIMIT');

    vi.stubGlobal('fetch', fakeServer({ '/hpo/package': { status: 200, body: { version: 'x' } } }));
    await expect(downloadPackage()).rejects.toThrow('BAD_RESPONSE');
    expect(storage.data.hpoPackage).toBeUndefined();
  });

  it('silince paket ve bilgisi gider', async () => {
    vi.stubGlobal('fetch', fakeServer({
      '/hpo/version': { status: 200, body: version('2026-09-01') },
      '/hpo/package': { status: 200, body: pkg('2026-09-01') },
    }));
    await downloadPackage();
    await deletePackage();
    expect(await getLocalInfo()).toBeNull();
    expect(await loadData()).toBeNull();
  });
});
