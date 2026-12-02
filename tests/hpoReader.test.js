// Content script'in HPO filtresi için tabloyu ve HPO kutusunu okuması.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { extractForHpo, parsePaging, readHpoTerms } from '../src/content/jqgridParser.js';
import { VARIANT_GRID_HTML } from './fixtures/varbankGrid.js';

// Gerçek Varbank'taki gibi sütun anahtarları sayı; sıra bilerek karışık (başlıkla bulunmalı).
const COLUMNS = [
  ['14', 'HGNC'],
  ['1', 'Chr'],
  ['2', 'Start'],
  ['5', 'Ref'],
  ['6', 'Alt'],
  ['9', 'EnsGene'],
  ['20', 'ConseqClass'],
  ['23', 'MutProt'],
  ['27', 'OMIM'],
  ['28', 'Orphanet'],
  ['44', 'A:PRID207:SID3261:AID100144:AHC-1P'],
];

function gridHtml(rows, paging) {
  const ths = COLUMNS.map(([k, label]) => `<th id="list10_${k}"><div id="jqgh_list10_${k}">${label}</div></th>`).join('');
  const trs = rows
    .map((values, i) => {
      const tds = COLUMNS.map(([k], j) => `<td aria-describedby="list10_${k}">${values[j]}</td>`).join('');
      return `<tr id="${i + 1}" class="jqgrow">${tds}</tr>`;
    })
    .join('');
  return `
    <div id="gbox_list10" class="ui-jqgrid">
      <div class="ui-jqgrid-titlebar"><span class="ui-jqgrid-title">Variation Data</span></div>
      <table class="ui-jqgrid-htable"><thead><tr class="ui-jqgrid-labels">${ths}</tr></thead></table>
      <table id="list10" class="ui-jqgrid-btable"><tbody><tr class="jqgfirstrow"><td></td></tr>${trs}</tbody></table>
      <div class="ui-paging-info">${paging}</div>
    </div>
    <textarea id="HPOlist"></textarea>`;
}

const ROWS = [
  ['ATP1A3', '19', '41984946', 'A', 'T', 'ENSG00000105409', 'MISSENSE', 'p.Val333Asp', '[MIM:614820]Alternating hemiplegia', 'AHC', 'GT=1/1;ARF=0.96;QD=27.7;DP=25;'],
  ['ATP1A3', '19', '41984946', 'A', 'T', 'ENSG00000105409', 'MISSENSE', 'p.Val322Asp', '[MIM:614820]Alternating hemiplegia', 'AHC', 'GT=1/1;ARF=0.96;QD=27.7;DP=25;'],
  ['', '21', '33909192', 'T', 'C', 'ENSG00000249209', 'MISSENSE,SPLICE', '<b>p.Lys73Arg</b>', '', 'AHC', ''],
];

beforeEach(() => {
  document.body.innerHTML = gridHtml(ROWS, 'View 1 - 3 of 5');
});

describe('parsePaging', () => {
  it('Varbank\'ın sayfa bilgisini okur', () => {
    expect(parsePaging('View 1 - 200 of 664')).toEqual({ shown: 200, total: 664 });
    expect(parsePaging('View 1 - 664 of 664')).toEqual({ shown: 664, total: 664 });
    expect(parsePaging('View 1 - 10,000 of 12,345')).toEqual({ shown: 10000, total: 12345 });
    expect(parsePaging('No records to view')).toEqual({ shown: 0, total: 0 });
    expect(parsePaging('')).toBeNull();
  });
});

describe('extractForHpo', () => {
  it('varyant tablosunu başlıklardan bulur ve satırları alan adlarıyla okur', () => {
    const result = extractForHpo(document);
    expect(result.ok).toBe(true);
    expect(result.data.gridId).toBe('list10');
    expect(result.data.rowsRead).toBe(3);
    expect(result.data.rows[0]).toMatchObject({
      symbol: 'ATP1A3',
      chr: '19',
      start: '41984946',
      ref: 'A',
      alt: 'T',
      ensGene: 'ENSG00000105409',
      conseqClass: 'MISSENSE',
      mutProt: 'p.Val333Asp',
      omim: '[MIM:614820]Alternating hemiplegia',
    });
  });

  it('hücreleri düz metin olarak okur, boş gen adını boş bırakır', () => {
    const row = extractForHpo(document).data.rows[2];
    expect(row.symbol).toBe('');
    expect(row.mutProt).toBe('p.Lys73Arg');
    expect(row.conseqClass).toBe('MISSENSE,SPLICE');
  });

  it('numune genotip sütununu başlığı olmadan, yalnızca değeriyle okur', () => {
    const result = extractForHpo(document);
    expect(result.data.sampleCount).toBe(1);
    expect(result.data.rows[0].samples).toEqual(['GT=1/1;ARF=0.96;QD=27.7;DP=25;']);
    expect(JSON.stringify(result)).not.toContain('SID3261');
  });

  it('isteğe bağlı sütunları okur, olmayanları eksik diye bildirmez', () => {
    const result = extractForHpo(document);
    expect(result.data.rows[0].orphanet).toBe('AHC');
    expect(result.data.rows[0].cadd).toBe('');
    expect(result.data.missingColumns).not.toContain('CADD Phred');
  });

  it('tabloda olmayan sütunları bildirir, satırda boş bırakır', () => {
    const result = extractForHpo(document);
    expect(result.data.missingColumns).toEqual(['Consequence', 'MutCDNA', 'VarFreq', 'pLI', 'Ih_wt/het/hom']);
    expect(result.data.rows[0].pli).toBe('');
  });

  it('sayfa bilgisinden ekrandaki ve toplam satır sayısını çıkarır', () => {
    expect(extractForHpo(document).data.paging).toEqual({ shown: 3, total: 5 });
  });

  it('EnsGene ve HGNC sütunu olmayan sayfada hata döner', () => {
    document.body.innerHTML = VARIANT_GRID_HTML; // HGNC var, EnsGene yok
    expect(extractForHpo(document)).toEqual({ ok: false, error: 'NO_VARIANT_GRID' });
  });
});

describe('readHpoTerms', () => {
  it('kutudaki HP kodlarını sırasıyla ve tekrarsız okur', () => {
    document.getElementById('HPOlist').value = 'HP:0002301 Hemiplegia\nhp:0001250; HP:0002301\nyanlış HP:123';
    expect(readHpoTerms(document)).toEqual({ ok: true, codes: ['HP:0002301', 'HP:0001250'] });
  });

  it('kutu boşsa boş liste, kutu yoksa hata', () => {
    expect(readHpoTerms(document)).toEqual({ ok: true, codes: [] });
    document.body.innerHTML = '';
    expect(readHpoTerms(document)).toEqual({ ok: false, error: 'NO_HPO_BOX' });
  });
});

describe('content script mesajları', () => {
  async function loadHandler() {
    vi.resetModules();
    const runtime = { id: 'ext', sendMessage: vi.fn(() => Promise.resolve()), onMessage: { addListener: vi.fn() } };
    globalThis.chrome = { runtime };
    await import('../src/content/index.js');
    const handler = runtime.onMessage.addListener.mock.calls[0][0];
    return (msg, senderId = 'ext') => {
      let response;
      handler(msg, { id: senderId }, (r) => (response = r));
      return response;
    };
  }

  it('EXTRACT_FOR_HPO satırları ve tablonun nesil numarasını döndürür', async () => {
    const send = await loadHandler();
    const first = send({ type: 'EXTRACT_FOR_HPO' });
    expect(first.ok).toBe(true);
    expect(first.data.rowsRead).toBe(3);
    expect(first.data.generation).toBeGreaterThan(0);
    expect(send({ type: 'EXTRACT_FOR_HPO' }).data.generation).toBe(first.data.generation);
  });

  it('READ_HPO_TERMS kutudaki kodları döndürür', async () => {
    const send = await loadHandler();
    document.getElementById('HPOlist').value = 'HP:0001250';
    expect(send({ type: 'READ_HPO_TERMS' })).toEqual({ ok: true, codes: ['HP:0001250'] });
  });

  it('başka eklentiden gelen mesaja cevap vermez', async () => {
    const send = await loadHandler();
    expect(send({ type: 'EXTRACT_FOR_HPO' }, 'baska')).toBeUndefined();
  });
});
