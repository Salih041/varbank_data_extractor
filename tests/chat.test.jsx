import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { buildAttachment, identifierColumns } from '../src/sidepanel/chat/attachment.js';
import SafeMarkdown, { linkifyCitations } from '../src/sidepanel/chat/SafeMarkdown.jsx';
import ChatView, { isExpired } from '../src/sidepanel/chat/ChatView.jsx';
import { MSG } from '../src/shared/messages.js';
import { normalize } from '../src/sidepanel/state/settings.js';
import { useConversations } from '../src/sidepanel/state/conversations.js';

const data = {
  source: { grid: 'list10', caption: 'Variation Data', tab: 'Variants', page: 'View 1 - 3 of 3' },
  columns: ['Chr', 'Start', 'Sample', 'HGNC'],
  rows: [
    { Chr: '1', Start: '100', Sample: 'P1', HGNC: 'A\tB' },
    { Chr: '2', Start: '200', Sample: 'P2', HGNC: 'C' },
    { Chr: '3', Start: '300', Sample: 'P3', HGNC: 'D' },
  ],
};

describe('buildAttachment', () => {
  it('TSV üretir, sekmeleri kaçırır ve tanımlayıcı sütunları çıkarır', () => {
    expect(identifierColumns(data.columns)).toEqual(['Sample']);
    expect(identifierColumns(['A:PRID946:SID23491:AID116383:NA12878', 'HGNC', 'Sample1', 'Owner'])).toEqual([
      'A:PRID946:SID23491:AID116383:NA12878',
      'Sample1',
      'Owner',
    ]);
    const a = buildAttachment(data, { maxChars: 10_000, excludeColumns: ['Sample'] });
    expect(a.columns).toEqual(['Chr', 'Start', 'HGNC']);
    expect(a.text).toContain('Chr\tStart\tHGNC');
    expect(a.text).toContain('1\t100\tA B');
    expect(a.text).not.toContain('P1');
    expect(a.includedRows).toBe(3);
  });

  it('boyut sınırında satırları kırpar ve not düşer', () => {
    const header = buildAttachment({ ...data, rows: [] }, { maxChars: 10_000 }).text.length;
    const a = buildAttachment(data, { maxChars: header + 20 });
    expect(a.includedRows).toBe(1);
    expect(a.text).toMatch(/only the first 1 of 3 rows/);
  });

  it('HPO sonucunda hastanın terimleri başlıkta, kimlik sütunu ayarından bağımsız', () => {
    const patientTerms = { used: ['HP:0002301 Hemiplegia', 'HP:0001250 Seizure'], tooGeneral: ['HP:0000118 Phenotypic abnormality'] };
    const a = buildAttachment({ ...data, patientTerms }, { maxChars: 10_000, excludeColumns: ['Sample'] });
    const lines = a.text.split('\n');
    expect(lines[1]).toBe('Patient phenotype (HPO terms used for filtering): HP:0002301 Hemiplegia; HP:0001250 Seizure');
    expect(lines[2]).toBe('Patient terms too general to filter by (not used): HP:0000118 Phenotypic abnormality');
    expect(a.patientTermCount).toBe(3);

    const plain = buildAttachment(data, { maxChars: 10_000 });
    expect(plain.text).not.toContain('Patient');
    expect(plain.patientTermCount).toBe(0);
  });
});

describe('SafeMarkdown', () => {
  it('ham HTML, script ve javascript: linklerini render etmez', () => {
    const md = [
      '**kalın** <script>window.__x=1</script> <img src=x onerror="window.__y=1">',
      '[kötü](javascript:alert(1)) [iyi](https://www.ncbi.nlm.nih.gov/clinvar/)',
      '![izleme](https://evil.example/p.png)',
      '| a | b |\n|---|---|\n| 1 | 2 |',
    ].join('\n\n');
    const { container } = render(<SafeMarkdown text={md} />);
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelector('strong').textContent).toBe('kalın');
    const links = [...container.querySelectorAll('a')];
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('href')).toBe('https://www.ncbi.nlm.nih.gov/clinvar/');
    expect(links[0].getAttribute('rel')).toContain('noopener');
    expect(container.textContent).toContain('[image: izleme]');
    expect(container.querySelector('table')).not.toBeNull();
    expect(window.__x).toBeUndefined();
    expect(window.__y).toBeUndefined();
  });

  it('【url】 biçimindeki kaynakları bağlantıya çevirir, javascript: çevrilmez', () => {
    expect(linkifyCitations('Benign【https://www.ncbi.nlm.nih.gov/clinvar/RCV1】.')).toBe(
      'Benign [ncbi.nlm.nih.gov](https://www.ncbi.nlm.nih.gov/clinvar/RCV1).',
    );
    expect(linkifyCitations('x【javascript:alert(1)】')).toBe('x【javascript:alert(1)】');
  });
});

// --- Sohbet ekranı (sahte service worker bağlantısıyla) -----------------------------

let ports;
let hasKey;

function fakePort() {
  const onMsg = [];
  return {
    posted: [],
    postMessage(m) {
      this.posted.push(m);
    },
    onMessage: { addListener: (f) => onMsg.push(f) },
    onDisconnect: { addListener: () => {} },
    disconnect() {},
    emit: (m) => act(() => onMsg.forEach((f) => f(m))),
  };
}

beforeEach(() => {
  ports = [];
  hasKey = true;
  // Hemen çalıştırır ve 0 döner: bir sonraki olay da yeniden çizim isteyebilsin.
  vi.stubGlobal('requestAnimationFrame', (cb) => {
    cb();
    return 0;
  });
  vi.stubGlobal('cancelAnimationFrame', () => {});
  vi.stubGlobal('chrome', {
    runtime: {
      connect: () => {
        const p = fakePort();
        ports.push(p);
        return p;
      },
      sendMessage: async (m) => (m.type === MSG.GET_KEY_STATUS ? { ok: true, hasKey } : { ok: true }),
    },
    storage: { local: { get: async () => ({}), set: async () => {}, remove: async () => {} } },
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function Harness({ onOpenSettings = () => {}, settings = normalize({}), pendingData = null }) {
  const store = useConversations(false);
  return (
    <ChatView
      settings={settings}
      store={store}
      pendingData={pendingData}
      setPendingData={() => {}}
      active
      onOpenSettings={onOpenSettings}
    />
  );
}

async function sendMessage(text) {
  const input = await screen.findByLabelText('Message');
  fireEvent.change(input, { target: { value: text } });
  fireEvent.click(screen.getByText('Send'));
  return ports.at(-1);
}

describe('süresi dolan sohbet', () => {
  const DAY = 24 * 60 * 60 * 1000;

  it('son mesajı 7 günden eski sohbet süresi dolmuş sayılır', () => {
    const now = Date.now();
    expect(isExpired([], now)).toBe(false);
    expect(isExpired([{ createdAt: now - 6 * DAY }], now)).toBe(false);
    expect(isExpired([{ createdAt: now - 9 * DAY }, { createdAt: now - 8 * DAY }], now)).toBe(true);
    expect(isExpired([{ createdAt: now - 9 * DAY }, { createdAt: now - DAY }], now)).toBe(false);
  });

  it('süresi dolan sohbette mesaj kutusu yerine uyarı ve yeni sohbet düğmesi çıkar', async () => {
    render(<Harness />);
    const port = await sendMessage('What does PEX10 do?');
    port.emit({ type: 'token', text: 'Peroxisome biogenesis.' });
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(Date.now() + 8 * DAY);
    port.emit({ type: 'done' });

    expect(screen.getByText(/older than 7 days/)).toBeTruthy();
    expect(screen.queryByLabelText('Message')).toBeNull();
    fireEvent.click(screen.getByText('Start a new chat'));
    expect(await screen.findByLabelText('Message')).toBeTruthy();
    vi.useRealTimers();
  });
});

describe('ChatView ve agent', () => {
  it('yalnızca yeni mesajı konuşma kimliğiyle gönderir', async () => {
    render(<Harness />);
    const port = await sendMessage('What does PEX10 do?');
    expect(port.posted).toEqual([
      { type: 'start', threadId: expect.stringMatching(/^[0-9a-f-]{36}$/), message: 'What does PEX10 do?', attachment: null },
    ]);
  });

  it('arama adımlarını, cevabı ve kaynakları gösterir', async () => {
    render(<Harness />);
    const port = await sendMessage('ClinVar class of BRCA2 p.Asn372His?');
    port.emit({ type: 'tool_start', query: 'BRCA2 p.Asn372His ClinVar' });
    port.emit({ type: 'tool_result', sources: [{ title: 'ClinVar - NCBI', url: 'https://www.ncbi.nlm.nih.gov/clinvar/' }] });
    port.emit({ type: 'token', text: 'It is ' });
    port.emit({ type: 'token', text: '**Benign**.' });
    port.emit({ type: 'summary' });
    port.emit({ type: 'done', provider: 'cloudflare' });

    expect(screen.getByText(/Older messages in this chat were summarized/)).toBeTruthy();

    expect(screen.getByText('Answered by Cloudflare (gpt-oss)')).toBeTruthy();
    expect(screen.getByText('BRCA2 p.Asn372His ClinVar')).toBeTruthy();
    expect(screen.getByText('Benign').tagName).toBe('STRONG');
    expect(screen.getByText('Sources (1)')).toBeTruthy();
    expect(screen.getByText('ClinVar - NCBI').getAttribute('href')).toBe('https://www.ncbi.nlm.nih.gov/clinvar/');
  });

  it('Varbank rehberi kaynakları bağlantısız, ayrı ayrı gösterilir', async () => {
    render(<Harness />);
    const port = await sendMessage('What does CI=HMPT mean?');
    port.emit({ type: 'tool_start', query: 'Varbank guide: caller letters in CI field' });
    port.emit({
      type: 'tool_result',
      sources: [
        { title: 'Varbank guide: Sample genotype fields: CI, CO and caller letters', url: null },
        { title: 'Varbank guide: Filters: quality control for SNVs and short INDELs', url: null },
      ],
    });
    port.emit({ type: 'token', text: 'H is HaplotypeCaller.' });
    port.emit({ type: 'done', provider: 'claude' });

    expect(screen.getByText('Varbank guide: caller letters in CI field')).toBeTruthy();
    expect(screen.getByText('Sources (2)')).toBeTruthy();
    expect(screen.getByText('Varbank guide: Sample genotype fields: CI, CO and caller letters').tagName).toBe('LI');
  });

  it('soru kartı: seçeneğe basınca o metin aynı konuşmaya cevap olarak gider', async () => {
    render(<Harness />);
    const first = await sendMessage('Which variant matters for my patient?');
    first.emit({ type: 'question', question: 'Which condition?', options: ['Zellweger syndrome', 'Breast cancer'] });
    first.emit({ type: 'done' });

    expect(screen.getByText('Which condition?')).toBeTruthy();
    expect(screen.getByLabelText('Message').placeholder).toBe('Type your answer…');
    fireEvent.click(screen.getByText('Zellweger syndrome'));

    const second = ports.at(-1);
    expect(second).not.toBe(first);
    expect(second.posted[0]).toMatchObject({ message: 'Zellweger syndrome', threadId: first.posted[0].threadId });
  });

  it('model düşünürken "Thinking…" gösterir, cevap gelince kaybolur', async () => {
    render(<Harness />);
    const port = await sendMessage('Which variant matters?');
    port.emit({ type: 'status', state: 'thinking' });
    expect(screen.getByText('Thinking…')).toBeTruthy();
    port.emit({ type: 'token', text: 'PEX10.' });
    expect(screen.queryByText('Thinking…')).toBeNull();
  });

  it('hata kodunu okunur metne çevirir ve tekrar deneme sunar', async () => {
    render(<Harness />);
    const port = await sendMessage('hi');
    port.emit({ type: 'error', error: 'RATE_LIMIT' });
    expect(screen.getByText(/per-minute limit reached/)).toBeTruthy();
    fireEvent.click(screen.getByText('Retry'));
    expect(ports.at(-1).posted[0]).toMatchObject({ message: 'hi' });
  });

  it('erişim anahtarı yoksa uyarır ve gönderimi kapatır', async () => {
    hasKey = false;
    const onOpenSettings = vi.fn();
    render(<Harness onOpenSettings={onOpenSettings} />);
    await screen.findByText(/needs an access key/);
    fireEvent.change(screen.getByLabelText('Message'), { target: { value: 'hi' } });
    expect(screen.getByText('Send').disabled).toBe(true);
    fireEvent.click(screen.getByText('Add it in Settings'));
    expect(onOpenSettings).toHaveBeenCalled();
  });

  it('ilk olay gecikirse "Server is waking up…" gösterir', async () => {
    render(<Harness />);
    const input = await screen.findByLabelText('Message');
    vi.useFakeTimers();
    try {
      fireEvent.change(input, { target: { value: 'hi' } });
      fireEvent.click(screen.getByText('Send'));
      const port = ports.at(-1);
      act(() => vi.advanceTimersByTime(3100));
      expect(screen.getByText('Server is waking up…')).toBeTruthy();
      port.emit({ type: 'token', text: 'Hello' });
      expect(screen.queryByText('Server is waking up…')).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('tablo verisinin gönderimi', () => {
  const table = {
    source: { grid: 'list10', caption: 'Variation Data', tab: 'Variants' },
    columns: ['HGNC', 'A:PRID1:SID2:AID3:S1'],
    rows: [{ HGNC: 'ATP1A3', 'A:PRID1:SID2:AID3:S1': 'GT=0/1' }],
  };
  const settingsV3 = (patch) => normalize({ settingsVersion: 3, ...normalize({}), ...patch });

  it('varsayılan ayarlarla onay sormadan, numune sütunuyla birlikte gönderir', async () => {
    render(<Harness pendingData={table} />);
    const port = await sendMessage('Summarize');
    expect(screen.queryByText('Send table data?')).toBeNull();
    expect(port.posted[0].attachment).toContain('A:PRID1:SID2:AID3:S1');
  });

  it('"her gönderimde onay sor" açıksa önce onay penceresi gösterir', async () => {
    render(<Harness pendingData={table} settings={settingsV3({ askEveryTime: true })} />);
    await sendMessage('Summarize');
    expect(screen.getByText('Send table data?')).toBeTruthy();
    expect(ports).toHaveLength(0);
    fireEvent.click(screen.getByText('Confirm and send'));
    expect(ports.at(-1).posted[0].attachment).toContain('ATP1A3');
  });

  it('gönderim ayarlardan kapatıldıysa göndermez ve söyler', async () => {
    render(<Harness pendingData={table} settings={settingsV3({ allowAiData: false })} />);
    await sendMessage('Summarize');
    expect(ports).toHaveLength(0);
    expect(screen.getByText(/turned off in Settings/)).toBeTruthy();
  });

  it('ayar açıksa numune adı/kimliği sütunları gönderilmez', async () => {
    render(<Harness pendingData={table} settings={settingsV3({ excludeIdColumns: true })} />);
    const port = await sendMessage('Summarize');
    expect(port.posted[0].attachment).not.toContain('PRID1');
    expect(port.posted[0].attachment).toContain('ATP1A3');
  });
});
