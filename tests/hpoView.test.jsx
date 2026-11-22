// HPO sekmesi (sahte sunucu, sahte chrome.storage ve sahte content script ile).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import HpoView from '../src/sidepanel/hpo/HpoView.jsx';
import { deletePackage } from '../src/sidepanel/hpo/hpoData.js';
import { HPO_PACKAGE, VARBANK_ROWS } from './fixtures/hpoPackage.js';

const TAB = { id: 7, url: 'https://varbank.ccg.uni-koeln.de/varbank2/' };

let storage;
let runtimeListeners;
let page; // content script'in döndüreceği durum

function fakeStorage() {
  const data = {};
  return {
    data,
    get: async (key) => (key in data ? { [key]: data[key] } : {}),
    set: async (obj) => Object.assign(data, obj),
    remove: async (keys) => keys.forEach((k) => delete data[k]),
  };
}

beforeEach(async () => {
  storage = fakeStorage();
  runtimeListeners = [];
  page = { rows: VARBANK_ROWS, total: 6, generation: 1, hpoBox: [] };

  vi.stubGlobal('fetch', vi.fn(async (url) => {
    const path = new URL(url).pathname;
    if (path === '/hpo/version')
      return { ok: true, status: 200, json: async () => ({ version: '2026-09-01', createdAt: 'x', sizeBytes: 1_700_000 }) };
    if (path === '/hpo/package') return { ok: true, status: 200, json: async () => HPO_PACKAGE };
    throw new TypeError('Failed to fetch');
  }));

  globalThis.chrome = {
    runtime: { id: 'ext', onMessage: { addListener: (f) => runtimeListeners.push(f), removeListener: () => {} } },
    storage: { local: storage },
    tabs: {
      sendMessage: vi.fn(async (_tabId, msg) => {
        if (msg.type === 'EXTRACT_FOR_HPO')
          return {
            ok: true,
            data: {
              gridId: 'list10', generation: page.generation, rows: page.rows, missingColumns: [],
              rowsRead: page.rows.length, paging: { shown: page.rows.length, total: page.total }, truncated: false,
            },
          };
        if (msg.type === 'READ_HPO_TERMS') return { ok: true, codes: page.hpoBox };
        if (msg.type === 'LIST_GRIDS')
          return { ok: true, loggedIn: true, grids: [{ gridId: 'list10', generation: page.generation, rowCount: page.rows.length }] };
        return { ok: false };
      }),
    },
  };
  await deletePackage(); // hpoData'nın bellekteki verisini sıfırlar
});

afterEach(() => cleanup());

async function renderWithData(props = {}) {
  render(<HpoView tab={TAB} onAttach={() => {}} {...props} />);
  fireEvent.click(await screen.findByRole('button', { name: /Download \(1.7 MB\)/ }));
  await screen.findByText('2026-09-01');
}

function addTerms(text) {
  fireEvent.change(screen.getByLabelText('HPO term'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Add' }));
}

describe('HpoView', () => {
  it('veri yokken indirme düğmesi gösterir, indirince sürümü gösterir', async () => {
    render(<HpoView tab={TAB} onAttach={() => {}} />);
    expect(await screen.findByText('HPO data is not downloaded yet.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Download/ }));
    expect(await screen.findByText('2026-09-01')).toBeTruthy();
    expect(storage.data.hpoPackage.version).toBe('2026-09-01');
    expect(screen.queryByRole('button', { name: /Download|Update/ })).toBeNull();
    // HPO lisansının istediği atıf ve sürüm
    expect(screen.getByText(/uses the Human Phenotype Ontology \(version 2026-09-01\)/)).toBeTruthy();
  });

  it('yapıştırılan kodları adlarıyla ve durumlarıyla gösterir', async () => {
    await renderWithData();
    addTerms('HP:0002301 HP:0000006 HP:9999999 HP:0099999');
    expect(screen.getByText('Hemiplegia', { exact: false })).toBeTruthy();
    expect(screen.getByText(/not a phenotype, skipped/)).toBeTruthy();
    expect(screen.getByText(/unknown code/)).toBeTruthy();
    expect(screen.getByText(/same as another term/)).toBeTruthy(); // eski kod, Hemiplegia'ya çevrilir
  });

  it('adla arar ve öneriden ekler', async () => {
    await renderWithData();
    fireEvent.change(screen.getByLabelText('HPO term'), { target: { value: 'epilep' } });
    fireEvent.click(await screen.findByRole('button', { name: /Seizure/ }));
    expect(screen.getByRole('button', { name: 'Remove HP:0001250' })).toBeTruthy();
  });

  it('Varbank\'ın HPO kutusundaki terimleri alır', async () => {
    page.hpoBox = ['HP:0001250'];
    await renderWithData();
    fireEvent.click(screen.getByRole('button', { name: /Take terms from Varbank/ }));
    expect(await screen.findByRole('button', { name: 'Remove HP:0001250' })).toBeTruthy();
  });

  it('filtreler: özet, skora göre sıra, eşleşme açıklaması; sınıfa göre sıralanabilir', async () => {
    await renderWithData();
    addTerms('HP:0002301 HP:0001250');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));

    expect(await screen.findByText(/2 matched · 1 no HPO record · 1 eliminated/)).toBeTruthy();
    // İlk tablo eşleşenler; satırlar kısa: gen, sınıf, skor, eşleşen terim sayısı
    const matched = () => document.querySelector('.variant-table').querySelectorAll('tr.variant-row');
    expect(matched()[0].textContent).toContain('ATP1A3');
    expect(matched()[0].textContent).toContain('1.21');
    expect(matched()[0].textContent).toContain('2/2');
    expect(screen.queryByText(/Hemiplegia ↔ Hemiplegia/)).toBeNull();

    // Satıra tıklayınca ayrıntı açılır
    fireEvent.click(matched()[0]);
    expect(screen.getByText(/Hemiplegia ↔ Hemiplegia \(1.00\)/)).toBeTruthy();
    expect(screen.getByText('weak match')).toBeTruthy();
    expect(screen.getByText(/3 transcripts/)).toBeTruthy();

    fireEvent.change(screen.getByDisplayValue('by score'), { target: { value: 'class' } });
    expect(matched()[0].textContent).toContain('SCN1A');
  });

  it('Varbank sayfasında satırların bir kısmı görünüyorsa uyarır', async () => {
    page.total = 664;
    await renderWithData();
    addTerms('HP:0002301');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    expect(await screen.findByText(/Only 6 of 664 rows are on the Varbank page/)).toBeTruthy();
  });

  it('tablo yeniden yüklenince sonucu eski diye işaretler, satır seçimi değişince işaretlemez', async () => {
    await renderWithData();
    addTerms('HP:0002301');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    await screen.findByText(/genes:/);
    const notify = () => act(async () => {
      for (const f of runtimeListeners) await f({ type: 'GRIDS_CHANGED' }, { id: 'ext', tab: { id: 7 } });
    });

    await notify(); // aynı nesil, aynı satır sayısı (ör. satır seçimi)
    expect(screen.queryByText(/The Varbank table has changed/)).toBeNull();

    page.generation = 2;
    await notify();
    expect(await screen.findByText(/The Varbank table has changed/)).toBeTruthy();
  });

  it('sohbete yalnızca eşleşenleri ya da eşleşenler + kayıt yok satırlarını gönderir', async () => {
    const onAttach = vi.fn();
    await renderWithData({ onAttach });
    addTerms('HP:0002301 HP:0001250');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    await screen.findByText(/All 2 variants fit/);

    fireEvent.click(screen.getByRole('button', { name: 'Add to chat' }));
    const matchedOnly = onAttach.mock.calls[0][0];
    expect(matchedOnly.columns).toContain('HPO_match');
    expect(matchedOnly.rows.map((r) => r.Gene)).toEqual(['ATP1A3', 'SCN1A']);

    fireEvent.change(screen.getByDisplayValue(/matched variants \(2\)/), { target: { value: 'withNoRecord' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add to chat' }));
    const withNoRecord = onAttach.mock.calls[1][0];
    expect(withNoRecord.rows.map((r) => `${r.Gene}:${r.Status}`)).toEqual(['ATP1A3:matched', 'SCN1A:matched', 'NOHPO:no HPO record']);
  });

  it('sohbet sınırına sığmayan satır sayısını söyler', async () => {
    await renderWithData({ maxChars: 2000 });
    page.rows = Array.from({ length: 40 }, (_, i) => ({ ...VARBANK_ROWS[0], start: String(1000 + i) }));
    addTerms('HP:0002301');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    expect(await screen.findByText(/Only the first \d+ of 40 variants fit/)).toBeTruthy();
  });

  it('Varbank sekmesi yoksa filtre düğmesi kapalı', async () => {
    render(<HpoView tab={null} onAttach={() => {}} />);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Filter variants' }).disabled).toBe(true));
    expect(screen.getByText(/Open a Varbank 2.0 tab/)).toBeTruthy();
  });
});

describe('HpoView eşikleri', () => {
  it('ayarlardan gelen en düşük IC terimleri "too general" yapar', async () => {
    await renderWithData({ thresholds: { minQuality: 0.3, minIc: 1.5 } });
    addTerms('HP:0002301 HP:0001250'); // Seizure IC 1 < 1,5
    expect(screen.getByText(/too general, skipped/)).toBeTruthy();
  });

  it('hiçbir terim kullanılamıyorsa genleri "Not filtered" bölümünde gösterir', async () => {
    await renderWithData({ thresholds: { minQuality: 0.3, minIc: 5 } });
    addTerms('HP:0002301 HP:0001250');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    expect(await screen.findByText(/None of the terms is specific enough/)).toBeTruthy();
    expect(screen.getByText(/0 matched · 1 no HPO record · 0 eliminated · 3 not filtered/)).toBeTruthy();
    expect(screen.getByText(/Not filtered \(\d+ variants\)/)).toBeTruthy();
  });
});
