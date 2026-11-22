import { describe, expect, it } from 'vitest';
import {
  compareTerm,
  findGene,
  prepareData,
  prepareTerms,
  REASON,
  runFilter,
} from '../src/shared/hpo/match.js';

// Küçük bir paket kurar. IC, Python'daki ic_hesapla gibi: -log2(terimi taşıyan gen / toplam gen).
function makePackage({ parents, genes, altIds = {}, phenotypeRoot }) {
  const terms = {};
  for (const [id, ps] of Object.entries(parents)) terms[id] = [`ad ${id}`, ps, []];

  const ancestors = (id) => new Set([id, ...(parents[id] ?? []).flatMap((p) => [...ancestors(p)])]);
  const count = {};
  const withTerms = Object.values(genes).filter((g) => g[3].length > 0);
  for (const [, , , direct] of withTerms) {
    const set = new Set(direct.flatMap((t) => [...ancestors(t)]));
    for (const t of set) count[t] = (count[t] ?? 0) + 1;
  }
  const total = withTerms.length;
  const ic = {};
  for (const [t, n] of Object.entries(count)) ic[t] = -Math.log2(n / total);

  return { version: 'test', phenotypeRoot, terms, altIds, genes, ic };
}

const gene = (symbol, direct, { ensembl = '', previous = [] } = {}) => [symbol, ensembl, previous, direct];

// Şartname bölüm 11'deki veri.
const acceptance = makePackage({
  parents: {
    ALL: [],
    PA: ['ALL'],
    NS: ['PA'],
    SZ: ['NS'],
    FOC: ['SZ'],
    GEN: ['SZ'],
    CARD: ['PA'],
    SKIN: ['PA'],
  },
  genes: {
    A: gene('A', ['FOC']),
    B: gene('B', ['SZ']),
    C: gene('C', ['GEN']),
    D: gene('D', ['NS']),
    E: gene('E', ['SKIN']),
    G: gene('G', ['CARD']),
  },
  altIds: { OLD: 'FOC' },
});

describe('kabul testi (hesap_modulu_sartnamesi.pdf, bölüm 11)', () => {
  const v = prepareData(acceptance);
  const result = runFilter(['a', 'A', 'B', 'C', 'D', 'E', 'G', 'YOKGEN', 'b'], ['OLD', 'PA', 'XXX'], v);
  const bySymbol = Object.fromEntries(result.rows.map((r) => [r.symbol, r.gene]));

  it('hasta terimleri: OLD -> FOC kullanılır, PA (IC 0) çıkarılır, XXX tanınmaz', () => {
    expect(result.terms.used).toHaveLength(1);
    expect(result.terms.used[0].id).toBe('FOC');
    expect(result.terms.used[0].ic).toBeCloseTo(2.585, 3);
    expect(result.terms.tooGeneral.map((t) => t.id)).toEqual(['PA']);
    expect(result.terms.unrecognized).toEqual(['XXX']);
  });

  it('a ve A: geçer, ortak terim FOC, kalite 1, skor ~2,58', () => {
    for (const s of ['a', 'A']) {
      const g = bySymbol[s];
      expect(g.passed).toBe(true);
      expect(g.reason).toBe(REASON.MATCHED);
      expect(g.matches).toEqual([{ term: 'FOC', common: 'FOC', quality: 1, weak: false }]);
      expect(g.score).toBeCloseTo(2.585, 3);
    }
  });

  it('B, C ve b: geçer, ortak terim SZ, kalite ~0,39, skor 1 (C kardeş terim)', () => {
    for (const s of ['B', 'C', 'b']) {
      const g = bySymbol[s];
      expect(g.passed).toBe(true);
      expect(g.reason).toBe(REASON.MATCHED);
      expect(g.matches).toEqual([{ term: 'FOC', common: 'SZ', quality: 0.39, weak: true }]);
      expect(g.score).toBeCloseTo(1, 6);
    }
  });

  it('D: elenir, skor ~0,58 (ortak terim NS, kalite ~0,23)', () => {
    const g = bySymbol.D;
    expect(g.passed).toBe(false);
    expect(g.reason).toBe(REASON.NO_MATCH);
    expect(g.score).toBeCloseTo(0.585, 3);
    const c = compareTerm('FOC', result.terms.used[0].ic, v.geneTerms.get('D'), v);
    expect(c.mica).toBe('NS');
    expect(c.quality).toBeCloseTo(0.226, 3);
  });

  it('E ve G: elenir, skor 0 (ortak terimlerin IC değeri 0)', () => {
    for (const s of ['E', 'G']) {
      expect(bySymbol[s].passed).toBe(false);
      expect(bySymbol[s].reason).toBe(REASON.NO_MATCH);
      expect(bySymbol[s].score).toBe(0);
    }
  });

  it('YOKGEN: geçer, "HPO kaydı yok", skor boş; kayıtsız sayısı 1', () => {
    expect(bySymbol.YOKGEN).toMatchObject({ passed: true, reason: REASON.NO_RECORD, score: null, matches: [] });
    expect(result.noRecordCount).toBe(1);
  });
});

describe('şartnamedeki diğer kurallar', () => {
  const v = prepareData(acceptance);

  it('kullanılacak terim yoksa her gen "ayırt edici hasta terimi yok" ile geçer', () => {
    const r = runFilter(['A', 'D'], ['PA'], v);
    for (const row of r.rows) {
      expect(row.gene).toMatchObject({ passed: true, reason: REASON.NO_USABLE_TERMS, score: null });
    }
  });

  it('hiçbir gende olmayan terim en yüksek IC (log2 toplam gen) ile kullanılır', () => {
    const pkg = structuredClone(acceptance);
    pkg.terms.RARE = ['ad RARE', ['FOC'], []];
    const t = prepareTerms(['RARE'], prepareData(pkg));
    expect(t.used[0].ic).toBeCloseTo(Math.log2(6), 6);
  });

  it('kalite eşiği ayardan gelir: 0,2 ile D de geçer', () => {
    const r = runFilter(['D'], ['FOC'], v, { minQuality: 0.2, minIc: 0.5 });
    expect(r.rows[0].gene.passed).toBe(true);
  });

  it('gen sembolü boş satır "gen yok" olarak işaretlenir', () => {
    const r = runFilter([{ symbol: '  ' }], ['FOC'], v);
    expect(r.rows[0].gene).toBeNull();
    expect(r.genes.size).toBe(0);
  });
});

describe('bizim eklediğimiz kurallar', () => {
  const pkg = makePackage({
    parents: {
      ROOT: [],
      PHENO: ['ROOT'],
      INHERIT: ['ROOT'],
      AD: ['INHERIT'],
      NS: ['PHENO'],
      SZ: ['NS'],
      HEMI: ['NS'],
      SKIN: ['PHENO'],
    },
    genes: {
      1: gene('MARS1', ['SZ', 'AD'], { ensembl: 'ENSG0001', previous: ['MARS', 'OLDX'] }),
      2: gene('KCNA1', ['HEMI'], { ensembl: 'ENSG0002' }),
      3: gene('SKN1', ['SKIN'], { ensembl: 'ENSG0003', previous: ['KCNA1', 'OLDX'] }),
      4: gene('OTHER', ['SKIN', 'AD']),
      5: gene('GPT', [], { ensembl: 'ENSG0005' }),
      6: gene('DPAGT1', ['SZ'], { previous: ['GPT'] }),
    },
    phenotypeRoot: 'PHENO',
  });
  const v = prepareData(pkg);

  it('belirti dalı dışındaki terim (ör. kalıtım biçimi) "belirti değil" olarak ayrılır', () => {
    const t = prepareTerms(['AD', 'SZ'], v);
    expect(t.notPhenotype.map((x) => x.id)).toEqual(['AD']);
    expect(t.used.map((x) => x.id)).toEqual(['SZ']);
  });

  it('kodlar boşluk ve küçük harfe dayanıklı, tekrarlar bir kez sayılır', () => {
    const t = prepareTerms([' sz ', 'SZ', ''], v);
    expect(t.used.map((x) => x.id)).toEqual(['SZ']);
  });

  it('gen eşleştirme sırası: Ensembl, güncel sembol, eski sembol', () => {
    expect(findGene({ ensGene: 'ENSG0001', symbol: 'YANLIS' }, v)).toEqual({ id: '1', via: 'ensembl' });
    expect(findGene({ symbol: 'mars1' }, v)).toEqual({ id: '1', via: 'symbol' });
    expect(findGene({ symbol: 'MARS' }, v)).toEqual({ id: '1', via: 'previous' });
    expect(findGene({ symbol: 'YOK' }, v)).toBeNull();
  });

  it('birden fazla gene ait eski sembol kullanılmaz', () => {
    expect(findGene({ symbol: 'OLDX' }, v)).toBeNull();
  });

  it('HGNC\'de olup HPO kaydı olmayan gen başka bir gene kaymaz (GPT vakası)', () => {
    for (const row of [{ symbol: 'GPT', ensGene: 'ENSG0005' }, { symbol: 'GPT' }]) {
      const g = runFilter([row], ['SZ'], v).rows[0].gene;
      expect(g).toMatchObject({ passed: true, reason: REASON.NO_RECORD, geneId: '5' });
    }
  });

  it('toplam gen sayısına yalnızca HPO kaydı olan genler girer', () => {
    expect(v.totalGenes).toBe(5);
  });

  it('güncel sembol, başka bir genin eski sembolünden önce gelir', () => {
    expect(findGene({ symbol: 'KCNA1' }, v)).toEqual({ id: '2', via: 'symbol' });
  });

  it('Varbank satırı eski adla gelse de Ensembl kimliğiyle değerlendirilir', () => {
    const r = runFilter([{ symbol: 'MARS', ensGene: 'ENSG0001' }], ['SZ'], v);
    expect(r.rows[0].gene).toMatchObject({ passed: true, geneId: '1', via: 'ensembl' });
  });

  it('aynı genin transkript satırları bir kez hesaplanır', () => {
    const rows = [
      { symbol: 'KCNA1', ensGene: 'ENSG0002' },
      { symbol: 'KCNA1', ensGene: 'ENSG0002' },
      { symbol: 'SKN1', ensGene: 'ENSG0003' },
    ];
    const r = runFilter(rows, ['HEMI'], v);
    expect(r.genes.size).toBe(2);
    expect(r.rows[0].gene).toBe(r.rows[1].gene);
    expect(r.rows[0].gene.passed).toBe(true);
    expect(r.rows[2].gene.passed).toBe(false);
  });
});
