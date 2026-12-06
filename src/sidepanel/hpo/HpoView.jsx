// "HPO" sekmesi: HPO verisini indir, hastanın terimlerini gir, varyant tablosunu filtrele.
// Hastanın terimleri yalnızca bellekte tutulur ve kaydedilmez. Kullanıcı sonucu sohbete
// eklemedikçe hiçbir yere gönderilmez.

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MSG } from '../../shared/messages.js';
import { HPO_DEFAULTS, prepareTerms, runFilter } from '../../shared/hpo/match.js';
import { errorText, sendToTab } from '../api.js';
import { downloadJson } from '../tables/exporters.js';
import { buildAttachment } from '../chat/attachment.js';
import { LIMITS } from '../../shared/limits.js';
import { checkForUpdate, downloadPackage, getLocalInfo, loadData } from './hpoData.js';
import { buildSections, genotypeText, matchText, parseCodes, searchTerms, termName, toChatData, toExport } from './hpoResult.js';

const HPO_ERRORS = {
  NETWORK: 'Could not reach the server. Check your internet connection.',
  NO_PACKAGE: 'The server has no HPO data yet.',
  RATE_LIMIT: 'Too many downloads from this network. Try again in an hour.',
  SERVER: 'The server is not responding right now. Try again later.',
  BAD_RESPONSE: 'The server sent invalid HPO data.',
  NO_VARIANT_GRID: 'No variant table on the page. Open the Variants tab in Varbank and click “Show variations”.',
  NO_HPO_BOX: 'Varbank’s HPO box was not found on this page.',
};
export const hpoError = (code) => HPO_ERRORS[code] || errorText(code);

const TERM_STATUS = {
  used: { label: '', className: 'term-chip' },
  tooGeneral: { label: 'too general, skipped', className: 'term-chip skipped' },
  notPhenotype: { label: 'not a phenotype, skipped', className: 'term-chip skipped' },
  unrecognized: { label: 'unknown code', className: 'term-chip bad' },
  duplicate: { label: 'same as another term', className: 'term-chip skipped' },
};

// Her girilen kodun durumu: kullanılacak, çok genel, belirti değil, tanınmayan.
// prepare: hasta terimlerini ayıran fonksiyon (gen düzeyi ya da hastalık düzeyi).
function termStatuses(codes, data, thresholds, prepare) {
  const statuses = new Map();
  if (!data) return statuses;
  const terms = prepare(codes, data, thresholds);
  for (const t of terms.used) statuses.set(t.original, { status: 'used', id: t.id });
  for (const t of terms.tooGeneral) statuses.set(t.original, { status: 'tooGeneral', id: t.id });
  for (const t of terms.notPhenotype) statuses.set(t.original, { status: 'notPhenotype', id: t.id });
  for (const code of terms.unrecognized) statuses.set(code, { status: 'unrecognized', id: code });
  for (const code of codes) if (!statuses.has(code)) statuses.set(code, { status: 'duplicate', id: code });
  return statuses;
}

export function DataStatus({ dataState, onDownload, label = 'HPO data' }) {
  const { status, local, remote, updateAvailable, busy, error } = dataState;
  if (status === 'loading') return <p className="hint">Checking {label}…</p>;

  return (
    <div className="box hpo-data">
      <div className="row-actions">
        <span>
          {local ? (
            <>
              {label}: <strong>{local.version}</strong>
            </>
          ) : (
            `${label} is not downloaded yet.`
          )}
        </span>
        <span className="spacer" />
        {(!local || updateAvailable) && remote && (
          <button type="button" className={local ? '' : 'primary'} disabled={busy} onClick={onDownload}>
            {busy ? 'Downloading…' : local ? `Update to ${remote.version}` : `Download (${(remote.sizeBytes / 1e6).toFixed(1)} MB)`}
          </button>
        )}
      </div>
      {error && <p className="hint error">{hpoError(error)}</p>}
      {/* HPO lisansı: kullanılan sürüm ve bu cümle gösterilmeli. Gen adları HGNC'den (CC0). */}
      {local && (
        <p className="hint">
          This product uses the Human Phenotype Ontology (version {local.version}). Find out more at{' '}
          <a href="https://hpo.jax.org" target="_blank" rel="noopener noreferrer">
            hpo.jax.org
          </a>
          . Gene names from HGNC.
        </p>
      )}
    </div>
  );
}

export function TermInput({ codes, setCodes, data, thresholds, tab, onMessage, prepare = prepareTerms }) {
  const [text, setText] = useState('');
  const statuses = useMemo(() => termStatuses(codes, data, thresholds, prepare), [codes, data, thresholds, prepare]);
  const suggestions = useMemo(() => (data && parseCodes(text).length === 0 ? searchTerms(text, data) : []), [text, data]);

  const addCodes = (newCodes) => {
    const next = [...codes];
    for (const code of newCodes) if (!next.includes(code)) next.push(code);
    setCodes(next);
  };

  const submit = (e) => {
    e.preventDefault();
    const pasted = parseCodes(text);
    if (pasted.length > 0) {
      addCodes(pasted);
      setText('');
    } else if (suggestions.length > 0) {
      addCodes([suggestions[0].id]);
      setText('');
    }
  };

  const readFromVarbank = async () => {
    const res = await sendToTab(tab.id, { type: MSG.READ_HPO_TERMS });
    if (!res.ok) onMessage(hpoError(res.error), 'error');
    else if (res.codes.length === 0) onMessage('Varbank’s HPO box is empty.', 'warn');
    else addCodes(res.codes);
  };

  return (
    <fieldset className="box">
      <legend>Patient phenotype (HPO terms)</legend>
      <form className="row-actions" onSubmit={submit}>
        <input
          type="search"
          className="term-input"
          placeholder={data ? 'Paste HP codes or search a term name' : 'Download HPO data first'}
          aria-label="HPO term"
          disabled={!data}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={!data || text.trim() === ''}>
          Add
        </button>
      </form>
      {suggestions.length > 0 && (
        <ul className="term-suggestions">
          {suggestions.map((s) => (
            <li key={s.id}>
              <button
                type="button"
                className="link"
                onClick={() => {
                  addCodes([s.id]);
                  setText('');
                }}
              >
                {s.name} <span className="muted">{s.id}{s.synonym ? ` · “${s.synonym}”` : ''}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {codes.length > 0 && (
        <ul className="term-chips">
          {codes.map((code) => {
            const info = statuses.get(code) || { status: 'used', id: code };
            const look = TERM_STATUS[info.status];
            return (
              <li key={code} className={look.className}>
                <span>
                  {data ? termName(info.id, data) : code} <span className="muted">{code}</span>
                  {info.id !== code && <span className="muted"> → {info.id}</span>}
                  {look.label && <em> · {look.label}</em>}
                </span>
                <button type="button" className="icon" aria-label={`Remove ${code}`} onClick={() => setCodes(codes.filter((c) => c !== code))}>
                  ×
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <div className="row-actions">
        <button type="button" className="link" disabled={!tab || !data} onClick={readFromVarbank}>
          Take terms from Varbank’s HPO box
        </button>
        <span className="spacer" />
        {codes.length > 0 && (
          <button type="button" className="link danger" onClick={() => setCodes([])}>
            Clear
          </button>
        )}
      </div>
    </fieldset>
  );
}

const FIRST_ROWS = 15;

// Bir varyantın açılınca görünen ayrıntısı.
function VariantDetail({ group, data }) {
  const first = group.rows[0];
  const prots = [...new Set(group.rows.map((r) => r.mutProt).filter(Boolean))];
  const matches = group.gene ? group.gene.matches : [];
  return (
    <div className="variant-detail">
      <div>
        <span className="muted">Position:</span> chr{first.chr}:{first.start} {first.ref}&gt;{first.alt}
        {group.rows.length > 1 && <span className="muted"> · {group.rows.length} transcripts</span>}
      </div>
      {genotypeText(first.samples) && (
        <div>
          <span className="muted">Genotype:</span> {genotypeText(first.samples)}
        </div>
      )}
      {prots.length > 0 && (
        <div>
          <span className="muted">Protein change:</span> {prots.join(', ')}
        </div>
      )}
      {matches.length > 0 && (
        <div>
          <span className="muted">Why it matched (patient term ↔ gene term, quality):</span>
          <ul className="match-list">
            {matches.map((m) => (
              <li key={m.term}>
                {matchText(m, data)}
                {m.weak && <span className="weak-tag">weak match</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {first.omim && (
        <div>
          <span className="muted">OMIM:</span> {first.omim}
        </div>
      )}
    </div>
  );
}

// Kısa tablo: her varyant bir satır. Satıra tıklayınca ayrıntı açılır.
// Uzun listelerde önce ilk 15 satır gösterilir.
// Disease sekmesi kendi ayrıntı bileşenini (Detail) verir ve en iyi hastalık sütununu açar (showDisease).
export function VariantTable({ groups, data, usedCount, Detail = VariantDetail, showDisease = false }) {
  const [openKey, setOpenKey] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const visible = showAll ? groups : groups.slice(0, FIRST_ROWS);
  if (groups.length === 0) return <p className="hint">None.</p>;

  return (
    <>
      <table className="variant-table">
        <thead>
          <tr>
            <th>Gene</th>
            <th>Class</th>
            <th title="Phenotype score: how specifically the gene fits the patient's terms">Score</th>
            {showDisease && <th title="The gene's disease that fits the patient best">Disease</th>}
            {usedCount > 0 && <th title="How many of the patient's terms this gene matches">Terms</th>}
          </tr>
        </thead>
        <tbody>
          {visible.map((group) => {
            const first = group.rows[0];
            const isOpen = openKey === group.key;
            const score = group.gene && group.gene.score !== null ? group.gene.score.toFixed(2) : '–';
            const matchCount = group.gene ? group.gene.matches.length : 0;
            return (
              <Fragment key={group.key}>
                <tr className={`variant-row${isOpen ? ' open' : ''}`} onClick={() => setOpenKey(isOpen ? null : group.key)}>
                  <td>
                    <span className="caret" aria-hidden="true">{isOpen ? '▾' : '▸'}</span> <strong>{first.symbol || first.ensGene}</strong>
                  </td>
                  <td>
                    <span className={`class-tag class-${(group.worst || 'other').toLowerCase()}`}>{group.worst || '—'}</span>
                  </td>
                  <td className="score">{score}</td>
                  {showDisease && <td className="disease-name">{group.gene && group.gene.best ? group.gene.best.name : '–'}</td>}
                  {usedCount > 0 && (
                    <td className="muted">
                      {matchCount}/{usedCount}
                    </td>
                  )}
                </tr>
                {isOpen && (
                  <tr className="detail-row">
                    <td colSpan={3 + (usedCount > 0 ? 1 : 0) + (showDisease ? 1 : 0)}>
                      <Detail group={group} data={data} />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
      {groups.length > FIRST_ROWS && (
        <button type="button" className="link" onClick={() => setShowAll(!showAll)}>
          {showAll ? 'Show fewer' : `Show all ${groups.length}`}
        </button>
      )}
    </>
  );
}

function Results({ state, data, stale, maxChars, onRefilter, onAttach, onMessage }) {
  const [sortMode, setSortMode] = useState('score');
  const sections = useMemo(() => buildSections(state.result, sortMode), [state.result, sortMode]);
  const { genes } = sections;
  const usedCount = state.result.terms.used.length;

  return (
    <section className="result hpo-result">
      {stale && (
        <p className="notice warn" role="status">
          The Varbank table has changed.{' '}
          <button type="button" className="link" onClick={onRefilter}>
            Filter again
          </button>
        </p>
      )}
      <p className="hpo-summary">
        <strong>{genes.total} genes:</strong> {genes.matched} matched · {genes.noRecord} no HPO record · {genes.eliminated} eliminated
        {genes.unfiltered > 0 && ` · ${genes.unfiltered} not filtered`}
      </p>
      {sections.noGene > 0 && <p className="hint">{sections.noGene} rows without a gene name were skipped.</p>}
      {usedCount === 0 && (
        <>
          <p className="notice warn">None of the terms is specific enough, so no gene was eliminated.</p>
          <details className="box" open>
            <summary>Not filtered ({sections.unfiltered.length} variants)</summary>
            <VariantTable groups={sections.unfiltered} data={data} usedCount={0} />
          </details>
        </>
      )}

      <div className="row-actions">
        <span className="field-label">Matched variants ({sections.matched.length})</span>
        <span className="spacer" />
        <label className="sort-mode">
          Sort{' '}
          <select value={sortMode} onChange={(e) => setSortMode(e.target.value)}>
            <option value="score">by score</option>
            <option value="class">by class (LOF first)</option>
          </select>
        </label>
      </div>
      <VariantTable groups={sections.matched} data={data} usedCount={usedCount} />

      <details className="box">
        <summary>No HPO record — kept, not filtered ({sections.noRecord.length} variants)</summary>
        <p className="hint">No phenotype is known for these genes yet, so they cannot be judged. Open a row to see its OMIM entry.</p>
        <VariantTable groups={sections.noRecord} data={data} usedCount={0} />
      </details>
      <details className="box">
        <summary>Eliminated ({sections.eliminated.length} variants)</summary>
        <VariantTable groups={sections.eliminated} data={data} usedCount={usedCount} />
      </details>

      <SendToChat state={state} sections={sections} data={data} maxChars={maxChars} onAttach={onAttach} onMessage={onMessage} />
      <div className="row-actions end">
        <button type="button" onClick={() => downloadJson(toExport(state, sections, data))}>
          Download JSON
        </button>
      </div>
    </section>
  );
}

// "Add [eşleşenler | eşleşenler + kayıt yok] to chat". Altında sohbet sınırına kaç satırın sığacağı yazar.
function SendToChat({ state, sections, data, maxChars, onAttach, onMessage }) {
  const [choice, setChoice] = useState('matched');
  const chatData = useMemo(() => toChatData(state, sections, data, choice), [state, sections, data, choice]);
  const fit = useMemo(() => buildAttachment(chatData, { maxChars }), [chatData, maxChars]);
  const total = chatData.rows.length;

  const add = () => {
    onAttach(chatData);
    onMessage(`${fit.includedRows} variants were added to the chat.`, 'ok');
  };

  return (
    <fieldset className="box send-to-chat">
      <legend>Send to AI chat</legend>
      <div className="row-actions">
        <label className="send-choice">
          <span>Add</span>
          <select value={choice} onChange={(e) => setChoice(e.target.value)}>
            <option value="matched">matched variants ({sections.matched.length})</option>
            <option value="withNoRecord">matched + no HPO record ({sections.matched.length + sections.noRecord.length})</option>
          </select>
          <span>to chat</span>
        </label>
        <span className="spacer" />
        <button type="button" className="primary" disabled={total === 0} onClick={add}>
          Add to chat
        </button>
      </div>
      {fit.includedRows < total ? (
        <p className="hint warn">
          Only the first {fit.includedRows} of {total} variants fit in the chat limit ({maxChars.toLocaleString('en-US')}{' '}
          characters, see Settings). Matched variants come first, best scores first.
        </p>
      ) : (
        <p className="hint">
          All {total} variants fit ({fit.charCount.toLocaleString('en-US')} characters). Sent columns: {chatData.columns.join(', ')}.
        </p>
      )}
    </fieldset>
  );
}

export default function HpoView({ tab, onAttach, thresholds = HPO_DEFAULTS, maxChars = LIMITS.DEFAULT_MAX_ATTACHMENT_CHARS }) {
  const [dataState, setDataState] = useState({ status: 'loading' });
  const [data, setData] = useState(null);
  const [codes, setCodes] = useState([]);
  const [state, setState] = useState(null); // son filtre: { result, rowsRead, paging, ... }
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  // Yeni mesaj gelince önceki mesajın zamanlayıcısı iptal edilir, yoksa yeni mesajı erken siler.
  const messageTimer = useRef(null);
  const showMessage = useCallback((text, kind = 'ok') => {
    setMessage({ text, kind });
    clearTimeout(messageTimer.current);
    messageTimer.current = setTimeout(() => setMessage(null), 4000);
  }, []);

  const refreshData = useCallback(async () => {
    let check;
    try {
      check = await checkForUpdate();
      setDataState({ status: 'ready', ...check, error: null });
    } catch (error) {
      // Sunucuya ulaşılamasa da daha önce indirilen veriyle çalışılabilir.
      setDataState({ status: 'ready', local: await getLocalInfo(), remote: null, updateAvailable: false, error: error.message });
    }
    setData(await loadData());
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  // Başka bir Varbank sekmesine geçilince önceki hastanın terimleri ve sonucu silinir.
  useEffect(() => {
    setCodes([]);
    setState(null);
    setStale(false);
  }, [tab?.id]);

  // Varbank'ta tablo değişirse sonuç "eski" olarak işaretlenir. Satır seçimi gibi küçük
  // değişiklikler sayılmaz: tablonun nesil numarası ya da satır sayısı değişmiş olmalı.
  useEffect(() => {
    if (!state || !tab) return undefined;
    const onMsg = async (msg, sender) => {
      if (msg?.type !== MSG.GRIDS_CHANGED || sender.id !== chrome.runtime.id || sender.tab?.id !== tab.id) return;
      const res = await sendToTab(tab.id, { type: MSG.LIST_GRIDS });
      if (!res.ok) return;
      const grid = res.grids.find((g) => g.gridId === state.gridId);
      if (!grid || grid.generation !== state.generation || grid.rowCount !== state.rowsRead) setStale(true);
    };
    chrome.runtime.onMessage.addListener(onMsg);
    return () => chrome.runtime.onMessage.removeListener(onMsg);
  }, [state, tab]);

  const download = async () => {
    setDataState((s) => ({ ...s, busy: true, error: null }));
    try {
      await downloadPackage();
      await refreshData();
      showMessage('HPO data is ready.');
    } catch (error) {
      setDataState((s) => ({ ...s, busy: false, error: error.message }));
    }
  };

  const filter = async () => {
    setBusy(true);
    const res = await sendToTab(tab.id, { type: MSG.EXTRACT_FOR_HPO });
    setBusy(false);
    if (!res.ok) {
      showMessage(hpoError(res.error), 'error');
      return;
    }
    const extracted = res.data;
    const paging = extracted.paging;
    setState({
      result: runFilter(extracted.rows, codes, data, thresholds),
      gridId: extracted.gridId,
      generation: extracted.generation,
      rowsRead: extracted.rowsRead,
      paging,
      pagingText: paging ? `${extracted.rowsRead} of ${paging.total} rows` : `${extracted.rowsRead} rows`,
      missingColumns: extracted.missingColumns,
      truncated: extracted.truncated,
      thresholds,
      filteredAt: new Date().toISOString(),
    });
    setStale(false);
  };

  const pageWarning = state && state.paging && state.paging.total > state.rowsRead;

  return (
    <div className="hpo-view">
      <DataStatus dataState={dataState} onDownload={download} />
      <TermInput codes={codes} setCodes={setCodes} data={data} thresholds={thresholds} tab={tab} onMessage={showMessage} />

      {!tab && <p className="hint">Open a Varbank 2.0 tab to filter its variant table.</p>}
      <button type="button" className="primary hpo-filter-button" disabled={!tab || !data || codes.length === 0 || busy} onClick={filter}>
        {busy ? 'Reading the table…' : 'Filter variants'}
      </button>

      {message && <p className={`notice ${message.kind}`} role="status">{message.text}</p>}

      {state && (
        <>
          <p className="hint">
            Scanned {state.rowsRead} rows{state.paging ? ` (Varbank shows ${state.paging.total} in total)` : ''}.
          </p>
          {pageWarning && (
            <p className="notice warn">
              Only {state.rowsRead} of {state.paging.total} rows are on the Varbank page, so the rest were not checked. At the
              bottom of the Variants table, set the page size to 10000 and filter again.
            </p>
          )}
          {state.missingColumns.length > 0 && (
            <p className="hint warn">Columns not found in the table: {state.missingColumns.join(', ')}.</p>
          )}
          <Results state={state} data={data} stale={stale} maxChars={maxChars} onRefilter={filter} onAttach={onAttach} onMessage={showMessage} />
        </>
      )}
    </div>
  );
}
