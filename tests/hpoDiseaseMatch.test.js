// Hastalık düzeyi HPO hesabı. Ağaç ve IC değerleri şartname sunumundaki örnekten:
//   Tüm terimler (0) > Fenotipik anormallik (0) > Sinir sistemi (1,32) > Nöbet (3,32) > Odaksal nöbet (5,32)
//   Fenotipik anormallik > İskelet (2) > Omurga (3) > Skolyoz (4);  Tüm terimler > Kalıtım > Otozomal dominant
import { describe, expect, it } from 'vitest';
import {
  evaluateDisease,
  evaluateGeneByDisease,
  patientTermIc,
  prepareDiseaseData,
  prepareDiseaseTerms,
  runDiseaseFilter,
  strengthLabel,
} from '../src/shared/hpo/diseaseMatch.js';
import { REASON } from '../src/shared/hpo/match.js';

const ALL = 'HP:0000001';
const PA = 'HP:0000118';
const NS = 'HP:0000707';
const SZ = 'HP:0001250';
const FOC = 'HP:0007359';
const SKEL = 'HP:0000924';
const SPINE = 'HP:0010674';
const SCOL = 'HP:0002650';
const MOI = 'HP:0000005';
const AD = 'HP:0000006';
const RARE = 'HP:0099999'; // hiçbir hastalıkta yok, IC'si kayıtlı değil

const pkg = {
  version: '2026-09-01',
  hpoaVersion: '2026-09-02',
  level: 'disease',
  phenotypeRoot: PA,
  terms: {
    [ALL]: ['All', [], []],
    [PA]: ['Phenotypic abnormality', [ALL], []],
    [NS]: ['Abnormality of the nervous system', [PA], []],
    [SZ]: ['Seizure', [NS], []],
    [FOC]: ['Focal-onset seizure', [SZ], []],
    [SKEL]: ['Abnormality of the skeletal system', [PA], []],
    [SPINE]: ['Abnormality of the vertebral column', [SKEL], []],
    [SCOL]: ['Scoliosis', [SPINE], []],
    [MOI]: ['Mode of inheritance', [ALL], []],
    [AD]: ['Autosomal dominant inheritance', [MOI], []],
    [RARE]: ['Rare focal thing', [FOC], []],
  },
  altIds: { 'HP:0002000': FOC },
  ic: { [ALL]: 0, [PA]: 0, [NS]: 1.32, [SZ]: 3.32, [FOC]: 5.32, [SKEL]: 2, [SPINE]: 3, [SCOL]: 4 },
  genes: {
    1: ['GENX', 'ENSG01', ['OLDX'], ['OMIM:111111', 'OMIM:222222', 'ORPHA:333333']],
    2: ['SKELONLY', 'ENSG02', [], ['OMIM:444444']],
    3: ['NODISEASE', 'ENSG03', [], []],
    4: ['-', '', [], ['OMIM:444444']], // HPO'da adı olmayan gen
  },
  diseases: {
    'OMIM:111111': ['Seizure-scoliosis syndrome', [SZ, SCOL], [AD]],
    'OMIM:222222': ['Focal epilepsy', [FOC], []],
    'ORPHA:333333': ['Skeletal disorder', [SPINE], []],
    'OMIM:444444': ['Scoliosis only', [SCOL], []],
  },
};

const data = prepareDiseaseData(pkg);
const used = (codes) => prepareDiseaseTerms(codes, data).used;

describe('prepareDiseaseData', () => {
  it('hastalıkların belirtilerini üst terimleriyle genişletir', () => {
    expect([...data.diseaseTerms.get('OMIM:111111')].sort()).toEqual([ALL, PA, NS, SZ, SKEL, SPINE, SCOL].sort());
  });

  it('hastalığı olmayan gen kayıtsız sayılır', () => {
    expect(data.geneTerms.has('3')).toBe(false);
    expect(data.geneTerms.get('1')).toHaveLength(3);
  });
});

describe('patientTermIc (hasta_ic_bul)', () => {
  it('kendi IC değeri varsa onu kullanır', () => {
    expect(patientTermIc(FOC, data)).toBe(5.32);
  });

  it('IC yoksa üst terimlerinin en yüksek IC değerini kullanır', () => {
    expect(patientTermIc(RARE, data)).toBe(5.32);
  });
});

describe('prepareDiseaseTerms', () => {
  it('terimleri dört gruba ayırır, eski kodu çevirir, tekrarı atar', () => {
    const terms = prepareDiseaseTerms(['HP:0002000', FOC, NS, AD, 'HP:1234567', ' '], data, { minQuality: 0.3, minIc: 1.5 });
    expect(terms.used).toEqual([{ id: FOC, ic: 5.32, original: 'HP:0002000' }]);
    expect(terms.tooGeneral.map((t) => t.id)).toEqual([NS]);
    expect(terms.notPhenotype.map((t) => t.id)).toEqual([AD]);
    expect(terms.unrecognized).toEqual(['HP:1234567']);
  });
});

describe('evaluateDisease', () => {
  it('sunumdaki örnek: Odaksal nöbet ↔ Nöbet, kalite 0,62, skor 3,32', () => {
    const d = evaluateDisease('OMIM:111111', used([FOC]), data);
    expect(d.details[0].common).toBe(SZ);
    expect(d.details[0].quality).toBe(0.62);
    expect(d.details[0].matched).toBe(true);
    expect(d.score).toBeCloseTo(3.32);
    expect(d.passed).toBe(true);
    expect(d.inheritance).toEqual([AD]);
    expect(strengthLabel(d.details[0].quality)).toBe('moderate');
  });

  it('ortak terim yalnızca kökse eşleşme yok', () => {
    const d = evaluateDisease('OMIM:444444', used([FOC]), data);
    expect(d.details[0].common).toBeNull();
    expect(d.passed).toBe(false);
    expect(d.score).toBe(0);
  });
});

describe('evaluateGeneByDisease', () => {
  it('en iyi hastalığı seçer: önce eşleşen terim sayısı, sonra skor', () => {
    // Odaksal nöbet: 222222 tam (5,32), 111111 kısmi (3,32). Skolyoz: yalnızca 111111.
    const gene = evaluateGeneByDisease({ symbol: 'GENX' }, used([FOC, SCOL]), data);
    expect(gene.reason).toBe(REASON.MATCHED);
    expect(gene.best.id).toBe('OMIM:111111'); // 2/2 terim, 222222 ise 1/2
    expect(gene.best.matchedCount).toBe(2);
    expect(gene.score).toBeCloseTo((3.32 + 4) / 2);
    expect(gene.diseases.map((d) => d.id)).toEqual(['OMIM:111111', 'OMIM:222222', 'ORPHA:333333']);
    expect(gene.matches).toHaveLength(2);
  });

  it('eşleşen terim sayısı eşitse yüksek skorlu hastalık önce gelir', () => {
    const gene = evaluateGeneByDisease({ symbol: 'GENX' }, used([FOC]), data);
    expect(gene.best.id).toBe('OMIM:222222');
    expect(gene.best.details[0].quality).toBe(1);
    expect(strengthLabel(1)).toBe('strong');
  });

  it('hiçbir hastalık eşleşmezse gen elenir, en yakın hastalık yine verilir', () => {
    const gene = evaluateGeneByDisease({ symbol: 'SKELONLY' }, used([FOC]), data);
    expect(gene.passed).toBe(false);
    expect(gene.reason).toBe(REASON.NO_MATCH);
    expect(gene.best.id).toBe('OMIM:444444');
  });

  it('pakette olmayan ya da hastalığı olmayan gen geçer: HPO kaydı yok', () => {
    expect(evaluateGeneByDisease({ symbol: 'NOPE' }, used([FOC]), data).reason).toBe(REASON.NO_RECORD);
    expect(evaluateGeneByDisease({ symbol: 'NODISEASE' }, used([FOC]), data).reason).toBe(REASON.NO_RECORD);
  });

  it('kullanılabilir terim yoksa gen elenmez', () => {
    const gene = evaluateGeneByDisease({ symbol: 'GENX' }, [], data);
    expect(gene.passed).toBe(true);
    expect(gene.reason).toBe(REASON.NO_USABLE_TERMS);
  });

  it('geni Ensembl kimliğiyle ve eski sembolüyle de bulur', () => {
    expect(evaluateGeneByDisease({ symbol: 'X', ensGene: 'ENSG01' }, used([FOC]), data).geneId).toBe('1');
    expect(evaluateGeneByDisease({ symbol: 'OLDX' }, used([FOC]), data).geneId).toBe('1');
  });
});

describe('strengthLabel', () => {
  it('eşik altını "none" sayar', () => {
    expect(strengthLabel(0.35)).toBe('weak');
    expect(strengthLabel(0.2)).toBe('none');
    expect(strengthLabel(0.35, 0.4)).toBe('none');
  });
});

describe('runDiseaseFilter', () => {
  it('her geni bir kez hesaplar, gen adı olmayan satırı ayırır', () => {
    const result = runDiseaseFilter([{ symbol: 'GENX' }, { symbol: 'GENX' }, 'SKELONLY', { symbol: '' }], [FOC], data);
    expect(result.genes.size).toBe(2);
    expect(result.rows[0].gene).toBe(result.rows[1].gene);
    expect(result.rows[3].gene).toBeNull();
    expect(result.terms.used).toHaveLength(1);
  });

  it('"-" gen adı sayılmaz', () => {
    const result = runDiseaseFilter([{ symbol: '-' }], [FOC], data);
    expect(result.rows[0].gene).toBeNull();
    expect(evaluateGeneByDisease({ symbol: '-' }, used([FOC]), data).reason).toBe(REASON.NO_RECORD);
  });
});
