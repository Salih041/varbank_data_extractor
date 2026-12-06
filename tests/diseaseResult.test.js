// Disease sekmesinin metin yardımcıları ve hastalık paketinin indirilmesi.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { prepareDiseaseData, runDiseaseFilter } from '../src/shared/hpo/diseaseMatch.js';
import { buildSections } from '../src/sidepanel/hpo/hpoResult.js';
import { inheritanceText, termMatchText, toDiseaseExport } from '../src/sidepanel/disease/diseaseResult.js';
import { diseaseStore } from '../src/sidepanel/disease/diseaseData.js';
import { geneStore } from '../src/sidepanel/hpo/hpoData.js';
import { DISEASE_PACKAGE } from './fixtures/diseasePackage.js';
import { VARBANK_ROWS } from './fixtures/hpoPackage.js';

const data = prepareDiseaseData(DISEASE_PACKAGE);

describe('diseaseResult', () => {
  it('ortak terim yoksa bunu söyler, kalıtım yoksa "unknown" yazar', () => {
    expect(termMatchText({ term: 'HP:0002301', common: null, quality: 0 }, data)).toBe('Hemiplegia: no shared phenotype');
    expect(inheritanceText({ inheritance: [] }, data)).toBe('unknown');
  });

  it('JSON dışa aktarmada hastalık sürümü, en iyi hastalık ve diğer hastalıklar var', () => {
    const result = runDiseaseFilter(VARBANK_ROWS, ['HP:0002301', 'HP:0001250'], data);
    const state = { result, pagingText: '6 rows', thresholds: { minQuality: 0.3, minIc: 0.5 }, filteredAt: 'now' };
    const out = toDiseaseExport(state, buildSections(result), data);
    expect(out.source).toMatchObject({ level: 'disease', hpoVersion: '2026-09-01', hpoaVersion: '2026-09-02' });
    expect(out.matched[0]).toMatchObject({
      gene: 'ATP1A3',
      disease: 'OMIM:614820 Alternating hemiplegia of childhood 2',
      diseaseMatch: '1/2 patient terms',
    });
    expect(out.matched[0].otherDiseases).toEqual([{ disease: 'OMIM:128235 Dystonia-12', matched: 0, score: 0.32 }]);
    expect(out.eliminated.map((g) => g.gene)).toEqual(['KRT1']);
  });
});

function fakeStorage() {
  const stored = {};
  return {
    stored,
    get: async (key) => (key in stored ? { [key]: stored[key] } : {}),
    set: async (obj) => Object.assign(stored, obj),
    remove: async (keys) => keys.forEach((k) => delete stored[k]),
  };
}

describe('diseaseStore', () => {
  let storage;
  beforeEach(async () => {
    storage = fakeStorage();
    vi.stubGlobal('chrome', { storage: { local: storage } });
    await diseaseStore.deletePackage();
  });

  it('gen paketinden bağımsızdır; "diseases" olmayan paketi reddeder', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      const path = new URL(url).pathname;
      if (path === '/hpo/disease/package') return { ok: true, status: 200, json: async () => ({ ...DISEASE_PACKAGE, diseases: undefined }) };
      return { ok: false, status: 404, json: async () => ({}) };
    }));
    await expect(diseaseStore.downloadPackage()).rejects.toThrow('BAD_RESPONSE');
    expect(storage.stored.diseasePackage).toBeUndefined();
    expect(await geneStore.getLocalInfo()).toBeNull();
  });

  it('indirilen paket hastalık verisi olarak hazırlanır', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      const path = new URL(url).pathname;
      if (path === '/hpo/disease/package') return { ok: true, status: 200, json: async () => DISEASE_PACKAGE };
      return { ok: true, status: 200, json: async () => ({ version: '2026-09-01', createdAt: 'x', sizeBytes: 1 }) };
    }));
    await diseaseStore.downloadPackage();
    const loaded = await diseaseStore.loadData();
    expect(loaded.level).toBe('disease');
    expect(loaded.diseaseTerms.size).toBe(5);
  });
});
