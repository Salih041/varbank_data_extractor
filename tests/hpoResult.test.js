import { describe, expect, it } from 'vitest';
import { prepareData, runFilter, HPO_DEFAULTS } from '../src/shared/hpo/match.js';
import { buildSections, genotypeText, parseCodes, searchTerms, toChatData, toExport } from '../src/sidepanel/hpo/hpoResult.js';
import { HPO_PACKAGE, PATIENT_CODES, VARBANK_ROWS } from './fixtures/hpoPackage.js';

const data = prepareData(HPO_PACKAGE);
const result = runFilter(VARBANK_ROWS, PATIENT_CODES, data);
const names = (groups) => groups.map((g) => g.rows[0].symbol);

describe('parseCodes ve searchTerms', () => {
  it('metindeki HP kodlarını tekrarsız toplar', () => {
    expect(parseCodes('hp:0002301, HP:0001250 HP:0002301 HP:12')).toEqual(['HP:0002301', 'HP:0001250']);
  });

  it('adla ve eş anlamlıyla arar, adı kelimeyle başlayan önce gelir', () => {
    expect(searchTerms('hemi', data).map((t) => t.name)).toEqual(['Hemiplegia']);
    expect(searchTerms('epileptic', data)).toEqual([{ id: 'HP:0001250', name: 'Seizure', synonym: 'Epileptic seizure' }]);
    expect(searchTerms('ab', data)).toEqual([]); // 3 harften kısa
  });
});

describe('buildSections', () => {
  it('varyantları bölümlere ayırır, transkriptleri birleştirir, gen sayılarını verir', () => {
    const s = buildSections(result);
    expect(names(s.matched)).toEqual(['ATP1A3', 'SCN1A']); // skora göre
    expect(s.matched[0].rows).toHaveLength(3);
    expect(names(s.noRecord)).toEqual(['NOHPO']);
    expect(names(s.eliminated)).toEqual(['KRT1']);
    expect(s.genes).toEqual({ matched: 2, noRecord: 1, eliminated: 1, unfiltered: 0, total: 4 });
  });

  it('sınıfa göre modda LOF önce gelir', () => {
    expect(names(buildSections(result, 'class').matched)).toEqual(['SCN1A', 'ATP1A3']);
  });

  it('ayırt edici terim yoksa varyantlar "filtrelenmedi" bölümüne gider', () => {
    const s = buildSections(runFilter(VARBANK_ROWS, ['HP:0000118'], data));
    expect(s.matched).toEqual([]);
    expect(names(s.unfiltered)).toEqual(['SCN1A', 'ATP1A3', 'KRT1']);
  });
});

describe('dışa aktarma', () => {
  const state = { result, pagingText: '6 of 6 rows', thresholds: HPO_DEFAULTS, filteredAt: '2026-11-20T00:00:00Z' };
  const sections = buildSections(result);

  it('JSON: terimler adlarıyla, eşleşmeler açıklamalarıyla', () => {
    const out = toExport(state, sections, data);
    expect(out.source.hpoVersion).toBe('2026-09-01');
    expect(out.patientTerms.used).toEqual(['HP:0002301 Hemiplegia', 'HP:0001250 Seizure']);
    expect(out.matched[0]).toMatchObject({
      gene: 'ATP1A3',
      class: 'MISSENSE',
      mutProt: 'p.Val333Asp, p.Val322Asp, p.Val335Asp',
      score: 1.21,
      matches: ['Hemiplegia ↔ Hemiplegia (1.00)', 'Seizure ↔ Abnormality of the nervous system (0.42)'],
    });
    expect(out.noHpoRecord[0].omim).toBe('[MIM:1]Some disease');
  });

  it('sohbet: yalnızca eşleşen varyantlar, HPO_match sütunuyla', () => {
    const chat = toChatData(state, sections, data);
    expect(chat.columns).toEqual(['Gene', 'Status', 'Variant', 'Class', 'Genotype', 'MutProt', 'VarFreq', 'pLI', 'Score', 'HPO_match', 'OMIM',
      'Orphanet', 'MedPred', 'CADD', 'VarInfo']);
    expect(chat.rows.map((r) => r.Gene)).toEqual(['ATP1A3', 'SCN1A']);
    expect(chat.rows[1].HPO_match).toBe('Seizure ↔ Seizure (1.00)');
    expect(chat.rows[1].Status).toBe('matched');
    expect(chat.patientTerms).toEqual({ used: ['HP:0002301 Hemiplegia', 'HP:0001250 Seizure'], tooGeneral: [] });
  });

  it('sohbet: çok genel terimler ayrı, fenotip olmayan ve tanınmayan kodlar yok', () => {
    const codes = ['HP:0002301', 'HP:0000118', 'HP:0000006', 'HP:1234567'];
    const r = runFilter(VARBANK_ROWS, codes, data);
    const chat = toChatData({ ...state, result: r }, buildSections(r), data);
    expect(chat.patientTerms.used).toEqual(['HP:0002301 Hemiplegia']);
    expect(chat.patientTerms.tooGeneral).toEqual(['HP:0000118 Phenotypic abnormality']);
  });

  it('sohbet: eşleşenler önce, ardından HPO kaydı olmayanlar', () => {
    const chat = toChatData(state, sections, data, 'withNoRecord');
    expect(chat.rows.map((r) => r.Status)).toEqual(['matched', 'matched', 'no HPO record']);
    expect(chat.rows[2]).toMatchObject({ Gene: 'NOHPO', Score: '', HPO_match: '', OMIM: '[MIM:1]Some disease' });
    expect(chat.source.caption).toBe('HPO filter: matched + no HPO record');
  });
});

describe('genotip', () => {
  it('Varbank genotip hücresini okunur hale getirir, numune kimliği eklemez', () => {
    expect(genotypeText(['GT=1/1;ARF=0.96;QD=27.7;DP=25;'])).toBe('hom 1/1 (DP 25, ARF 0.96)');
    expect(genotypeText(['GT=0/1;ARF=0.45;DP=31'])).toBe('het 0/1 (DP 31, ARF 0.45)');
    expect(genotypeText(['GT=0/1;DP=30', '', 'GT=0/0;DP=12'])).toBe('S1: het 0/1 (DP 30); S3: wt 0/0 (DP 12)');
    expect(genotypeText([])).toBe('');
    expect(genotypeText(['garip değer'])).toBe('garip değer');
  });

  it('sohbet verisinde Genotype sütunu dolu', () => {
    const state = { result, pagingText: '', thresholds: HPO_DEFAULTS, filteredAt: '' };
    const chat = toChatData(state, buildSections(result), data);
    expect(chat.rows[0].Genotype).toBe('het 0/1 (DP 31, ARF 0.45)');
  });
});
