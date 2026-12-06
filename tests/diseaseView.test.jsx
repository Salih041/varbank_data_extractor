// Disease sekmesi (sahte sunucu, sahte chrome.storage ve sahte content script ile).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import DiseaseView from '../src/sidepanel/disease/DiseaseView.jsx';
import { diseaseStore } from '../src/sidepanel/disease/diseaseData.js';
import { DISEASE_PACKAGE } from './fixtures/diseasePackage.js';
import { VARBANK_ROWS } from './fixtures/hpoPackage.js';

const TAB = { id: 7, url: 'https://varbank.ccg.uni-koeln.de/varbank2/' };

let storage;
let fetchMock;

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
  fetchMock = vi.fn(async (url) => {
    const path = new URL(url).pathname;
    if (path === '/hpo/disease/version')
      return { ok: true, status: 200, json: async () => ({ version: '2026-09-01', createdAt: 'x', sizeBytes: 1_800_000 }) };
    if (path === '/hpo/disease/package') return { ok: true, status: 200, json: async () => DISEASE_PACKAGE };
    throw new TypeError('Failed to fetch');
  });
  vi.stubGlobal('fetch', fetchMock);

  globalThis.chrome = {
    runtime: { id: 'ext', onMessage: { addListener: () => {}, removeListener: () => {} } },
    storage: { local: storage },
    tabs: {
      sendMessage: vi.fn(async (_tabId, msg) => {
        if (msg.type === 'EXTRACT_FOR_HPO')
          return {
            ok: true,
            data: {
              gridId: 'list10', generation: 1, rows: VARBANK_ROWS, missingColumns: [],
              rowsRead: VARBANK_ROWS.length, paging: { shown: 6, total: 6 }, truncated: false,
            },
          };
        if (msg.type === 'READ_HPO_TERMS') return { ok: true, codes: [] };
        return { ok: false };
      }),
    },
  };
  await diseaseStore.deletePackage();
});

afterEach(() => cleanup());

async function renderWithData(props = {}) {
  render(<DiseaseView tab={TAB} onAttach={() => {}} {...props} />);
  fireEvent.click(await screen.findByRole('button', { name: /Download \(1.8 MB\)/ }));
  await screen.findByText('2026-09-01');
}

function addTerms(text) {
  fireEvent.change(screen.getByLabelText('HPO term'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Add' }));
}

const matchedRows = () => document.querySelector('.variant-table').querySelectorAll('tr.variant-row');

describe('DiseaseView', () => {
  it('hastalık paketini kendi adresinden indirir ve ayrı anahtarda saklar', async () => {
    await renderWithData();
    expect(storage.data.diseasePackage.level).toBe('disease');
    expect(storage.data.hpoPackage).toBeUndefined();
    const paths = fetchMock.mock.calls.map(([url]) => new URL(url).pathname);
    expect(paths).toContain('/hpo/disease/package');
    expect(paths).not.toContain('/hpo/package');
    expect(screen.getAllByText(/HPO disease data/).length).toBeGreaterThan(0);
  });

  it('filtreler: en iyi hastalık sütunu, x/y terim, ayrıntıda kalıtım ve diğer hastalıklar', async () => {
    await renderWithData();
    addTerms('HP:0002301 HP:0001250');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));

    expect(await screen.findByText(/2 matched · 1 no HPO record · 1 eliminated/)).toBeTruthy();
    const first = matchedRows()[0];
    expect(first.textContent).toContain('ATP1A3');
    expect(first.textContent).toContain('Alternating hemiplegia of childhood 2');
    expect(first.textContent).toContain('1.32');
    expect(first.textContent).toContain('1/2');

    fireEvent.click(first);
    expect(screen.getByText('Best matching disease:')).toBeTruthy();
    expect(screen.getByText(/Autosomal dominant inheritance/)).toBeTruthy();
    expect(screen.getByText(/Hemiplegia ↔ Hemiplegia \(1.00\)/)).toBeTruthy();
    expect(screen.getByText('strong match')).toBeTruthy();
    expect(screen.getByText(/Other diseases of this gene \(1\)/)).toBeTruthy();
    expect(screen.getByText(/OMIM:128235 Dystonia-12/)).toBeTruthy();
  });

  it('sohbete hastalık sütunlarıyla gönderir', async () => {
    const onAttach = vi.fn();
    await renderWithData({ onAttach });
    addTerms('HP:0002301 HP:0001250');
    fireEvent.click(screen.getByRole('button', { name: 'Filter variants' }));
    await screen.findByText(/All 2 variants fit/);

    fireEvent.click(screen.getByRole('button', { name: 'Add to chat' }));
    const chat = onAttach.mock.calls[0][0];
    expect(chat.source.caption).toBe('HPO disease filter: matched variants');
    expect(chat.patientTerms.used).toEqual(['HP:0002301 Hemiplegia', 'HP:0001250 Seizure']);
    expect(chat.rows[0]).toMatchObject({
      Gene: 'ATP1A3',
      Status: 'matched',
      Disease: 'OMIM:614820 Alternating hemiplegia of childhood 2',
      Inheritance: 'Autosomal dominant inheritance',
      Disease_match: '1/2 patient terms',
      HPO_match: 'Hemiplegia ↔ Hemiplegia (1.00)',
    });
  });

  it('kendi eşiklerini kullanır', async () => {
    await renderWithData({ thresholds: { minQuality: 0.3, minIc: 1.5 } });
    addTerms('HP:0002301 HP:0001250'); // Seizure IC 1,32 < 1,5
    expect(screen.getByText(/too general, skipped/)).toBeTruthy();
  });

  it('Varbank sekmesi yoksa filtre düğmesi kapalı', async () => {
    render(<DiseaseView tab={null} onAttach={() => {}} />);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Filter variants' }).disabled).toBe(true));
  });
});
