// "Disease" sekmesi: hastalık düzeyinde HPO filtresi. Hasta, varyantlı genin bağlı olduğu her hastalıkla
// ayrı ayrı karşılaştırılır; en az bir hastalıkla eşleşen gen geçer. HPO sekmesinden bağımsızdır:
// kendi veri paketi, kendi terim listesi ve kendi eşikleri var. Terimler yalnızca bellekte tutulur.

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MSG } from '../../shared/messages.js';
import { HPO_DEFAULTS } from '../../shared/hpo/match.js';
import { prepareDiseaseTerms, runDiseaseFilter } from '../../shared/hpo/diseaseMatch.js';
import { sendToTab } from '../api.js';
import { downloadJson } from '../tables/exporters.js';
import { buildAttachment } from '../chat/attachment.js';
import { LIMITS } from '../../shared/limits.js';
import { DataStatus, TermInput, VariantTable, hpoError } from '../hpo/HpoView.jsx';
import { buildSections, genotypeText } from '../hpo/hpoResult.js';
import { diseaseStore } from './diseaseData.js';
import {
  DISEASE_CHAT_CHOICES,
  diseaseLabel,
  diseaseMatchText,
  inheritanceText,
  matchStrength,
  termMatchText,
  toDiseaseChatData,
  toDiseaseExport,
} from './diseaseResult.js';

// Bir varyantın açılınca görünen ayrıntısı: en iyi hastalık, her hasta teriminin eşleşmesi, diğer hastalıklar.
function DiseaseDetail({ group, data }) {
  const first = group.rows[0];
  const prots = [...new Set(group.rows.map((r) => r.mutProt).filter(Boolean))];
  const gene = group.gene;
  const best = gene ? gene.best : null;
  const others = gene ? gene.diseases.slice(1) : [];
  const minQuality = data.thresholds ? data.thresholds.minQuality : HPO_DEFAULTS.minQuality;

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
      {best && (
        <div>
          <span className="muted">{best.passed ? 'Best matching disease:' : 'Closest disease (no match):'}</span>{' '}
          <strong>{diseaseLabel(best)}</strong>
          <div>
            <span className="muted">Inheritance:</span> {inheritanceText(best, data)} ·{' '}
            {diseaseMatchText(best, best.details.length)} matched
          </div>
          <ul className="match-list">
            {best.details.map((d) => (
              <li key={d.term}>
                {termMatchText(d, data)} <span className={d.matched ? 'weak-tag' : 'muted'}>{matchStrength(d, minQuality)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {others.length > 0 && (
        <details>
          <summary className="muted">Other diseases of this gene ({others.length})</summary>
          <ul className="match-list">
            {others.map((d) => (
              <li key={d.id}>
                {d.passed ? `${d.matchedCount} matched` : 'no match'} · {diseaseLabel(d)} · score {d.score.toFixed(2)}
              </li>
            ))}
          </ul>
        </details>
      )}
      {first.omim && (
        <div>
          <span className="muted">OMIM:</span> {first.omim}
        </div>
      )}
    </div>
  );
}

function Results({ state, data, stale, maxChars, onRefilter, onAttach, onMessage }) {
  const [sortMode, setSortMode] = useState('score');
  const sections = useMemo(() => buildSections(state.result, sortMode), [state.result, sortMode]);
  const { genes } = sections;
  const usedCount = state.result.terms.used.length;
  // Ayrıntıdaki güç etiketi, filtrenin kullandığı kalite eşiğine göre yazılır.
  const detailData = useMemo(() => ({ ...data, thresholds: state.thresholds }), [data, state.thresholds]);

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
            <VariantTable groups={sections.unfiltered} data={detailData} usedCount={0} Detail={DiseaseDetail} />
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
      <VariantTable groups={sections.matched} data={detailData} usedCount={usedCount} Detail={DiseaseDetail} showDisease />

      <details className="box">
        <summary>No HPO record — kept, not filtered ({sections.noRecord.length} variants)</summary>
        <p className="hint">No disease with known phenotypes is linked to these genes yet, so they cannot be judged.</p>
        <VariantTable groups={sections.noRecord} data={detailData} usedCount={0} Detail={DiseaseDetail} />
      </details>
      <details className="box">
        <summary>Eliminated ({sections.eliminated.length} variants)</summary>
        <VariantTable groups={sections.eliminated} data={detailData} usedCount={usedCount} Detail={DiseaseDetail} showDisease />
      </details>

      <SendToChat state={state} sections={sections} data={data} maxChars={maxChars} onAttach={onAttach} onMessage={onMessage} />
      <div className="row-actions end">
        <button type="button" onClick={() => downloadJson(toDiseaseExport(state, sections, data))}>
          Download JSON
        </button>
      </div>
    </section>
  );
}

function SendToChat({ state, sections, data, maxChars, onAttach, onMessage }) {
  const [choice, setChoice] = useState('matched');
  const chatData = useMemo(() => toDiseaseChatData(state, sections, data, choice), [state, sections, data, choice]);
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
            <option value="matched">{DISEASE_CHAT_CHOICES.matched} ({sections.matched.length})</option>
            <option value="withNoRecord">
              {DISEASE_CHAT_CHOICES.withNoRecord} ({sections.matched.length + sections.noRecord.length})
            </option>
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

export default function DiseaseView({ tab, onAttach, thresholds = HPO_DEFAULTS, maxChars = LIMITS.DEFAULT_MAX_ATTACHMENT_CHARS }) {
  const [dataState, setDataState] = useState({ status: 'loading' });
  const [data, setData] = useState(null);
  const [codes, setCodes] = useState([]);
  const [state, setState] = useState(null);
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  const messageTimer = useRef(null);
  const showMessage = useCallback((text, kind = 'ok') => {
    setMessage({ text, kind });
    clearTimeout(messageTimer.current);
    messageTimer.current = setTimeout(() => setMessage(null), 4000);
  }, []);

  const refreshData = useCallback(async () => {
    try {
      const check = await diseaseStore.checkForUpdate();
      setDataState({ status: 'ready', ...check, error: null });
    } catch (error) {
      // Sunucuya ulaşılamasa da daha önce indirilen veriyle çalışılabilir.
      setDataState({ status: 'ready', local: await diseaseStore.getLocalInfo(), remote: null, updateAvailable: false, error: error.message });
    }
    setData(await diseaseStore.loadData());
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

  // Varbank'ta tablo yeniden yüklenirse sonuç "eski" olarak işaretlenir (HPO sekmesindeki kuralın aynısı).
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
      await diseaseStore.downloadPackage();
      await refreshData();
      showMessage('HPO disease data is ready.');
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
      result: runDiseaseFilter(extracted.rows, codes, data, thresholds),
      gridId: extracted.gridId,
      generation: extracted.generation,
      rowsRead: extracted.rowsRead,
      paging,
      pagingText: paging ? `${extracted.rowsRead} of ${paging.total} rows` : `${extracted.rowsRead} rows`,
      missingColumns: extracted.missingColumns,
      thresholds,
      filteredAt: new Date().toISOString(),
    });
    setStale(false);
  };

  const pageWarning = state && state.paging && state.paging.total > state.rowsRead;

  return (
    <div className="hpo-view">
      <p className="hint">
        Disease-level filter: the patient is compared with each disease linked to a gene separately. A gene passes if at
        least one of its diseases matches.
      </p>
      <DataStatus dataState={dataState} onDownload={download} label="HPO disease data" />
      <TermInput
        codes={codes}
        setCodes={setCodes}
        data={data}
        thresholds={thresholds}
        tab={tab}
        onMessage={showMessage}
        prepare={prepareDiseaseTerms}
      />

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
