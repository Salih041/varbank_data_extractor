import { describe, expect, it } from 'vitest';
import { groupVariants, sortVariants, variantKey, worstClass } from '../src/shared/hpo/rank.js';

const row = (symbol, start, conseqClass, score) => ({
  chr: '1',
  start: String(start),
  ref: 'A',
  alt: 'G',
  symbol,
  conseqClass,
  gene: score === undefined ? null : { score },
});

describe('worstClass', () => {
  it('birden fazla sınıfta en ağırını seçer', () => {
    expect(worstClass('MISSENSE,SPLICE')).toBe('SPLICE');
    expect(worstClass('splice, lof')).toBe('LOF');
    expect(worstClass('MISSENSE')).toBe('MISSENSE');
  });

  it('listede olmayan sınıf "diğer" sayılır, boş değer boş döner', () => {
    expect(worstClass('SYNONYMOUS,MISSENSE')).toBe('MISSENSE');
    expect(worstClass('SYNONYMOUS')).toBe('SYNONYMOUS');
    expect(worstClass('')).toBe('');
  });
});

describe('groupVariants', () => {
  it('aynı varyantın transkript satırlarını tek grupta toplar, en ağır sınıfı alır', () => {
    const groups = groupVariants([
      row('ATP1A3', 100, 'MISSENSE', 3),
      row('ATP1A3', 100, 'MISSENSE,SPLICE', 3),
      row('ATP1A3', 100, 'MISSENSE', 3),
      row('ATP1A3', 200, 'LOF', 3),
    ]);
    expect(groups).toHaveLength(2);
    expect(groups[0].rows).toHaveLength(3);
    expect(groups[0].worst).toBe('SPLICE');
    expect(groups[1].worst).toBe('LOF');
    expect(variantKey(groups[0].rows[0])).toBe('1:100:A:G');
  });

  it('konum bilgisi olmayan satırları birleştirmez', () => {
    const groups = groupVariants([{ symbol: 'X' }, { symbol: 'X' }]);
    expect(groups).toHaveLength(2);
  });
});

describe('sortVariants', () => {
  const groups = groupVariants([
    row('MIS_HIGH', 1, 'MISSENSE', 5),
    row('LOF_LOW', 2, 'LOF', 1),
    row('SPL_HIGH', 3, 'SPLICE', 5),
    row('NO_SCORE', 4, 'LOF', null),
    row('LOF_HIGH', 5, 'LOF', 5),
  ]);
  const order = (list) => list.map((g) => g.rows[0].symbol);

  it('önce skor; skor eşitse LOF -> SPLICE -> MISSENSE; skoru olmayan sona', () => {
    expect(order(sortVariants(groups))).toEqual(['LOF_HIGH', 'SPL_HIGH', 'MIS_HIGH', 'LOF_LOW', 'NO_SCORE']);
  });

  it('"sınıfa göre" modunda önce sınıf, sonra skor', () => {
    expect(order(sortVariants(groups, 'class'))).toEqual(['LOF_HIGH', 'LOF_LOW', 'NO_SCORE', 'SPL_HIGH', 'MIS_HIGH']);
  });
});
