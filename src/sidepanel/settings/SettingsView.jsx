import { useEffect, useState } from 'react';
import { MSG } from '../../shared/messages.js';
import { LIMITS } from '../../shared/limits.js';
import { formatTokens, estimateTokens } from '../../shared/tokens.js';
import { DEFAULT_SETTINGS, HPO_THRESHOLD_RANGES } from '../../shared/config.js';
import { errorText, sendToBackground } from '../api.js';
import { TextSizePicker } from './TextSize.jsx';

// AI sohbeti davetle açılır: sunucu yalnızca bu anahtarı bilenlerin isteklerini kabul eder.
const MIN_ACCESS_KEY_CHARS = 12;

function AccessKeyForm() {
  const [status, setStatus] = useState(null);
  const [key, setKey] = useState('');
  const [storage, setStorage] = useState('local');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  useEffect(() => {
    sendToBackground({ type: MSG.GET_KEY_STATUS }).then(setStatus);
  }, []);

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    const res = await sendToBackground({ type: MSG.SET_ACCESS_KEY, key, storage });
    setBusy(false);
    setKey(''); // anahtar bellekte/arayüzde tutulmaz
    if (res.ok) {
      setStatus(res);
      setMsg({ kind: 'ok', text: 'Access key verified and saved.' });
    } else setMsg({ kind: 'error', text: errorText(res.error) });
  }

  async function clear() {
    const res = await sendToBackground({ type: MSG.CLEAR_ACCESS_KEY });
    if (res.ok) setStatus(res);
    setMsg({ kind: 'ok', text: 'Access key removed.' });
  }

  return (
    <fieldset className="box">
      <legend>AI access key</legend>
      {status?.hasKey ? (
        <p>
          Saved: <code>••••{status.last4}</code> ({status.storage === 'session' ? 'this browser session only' : 'on this device'}){' '}
          <button type="button" className="link danger" onClick={clear}>
            Remove
          </button>
        </p>
      ) : (
        <p className="hint">
          The AI chat is available by invitation. Enter the access key you were given. Table extraction works without
          it.
        </p>
      )}
      <form onSubmit={save} className="stack">
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder="Access key"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          aria-label="Access key"
        />
        <div className="radio-row options">
          <label>
            <input type="radio" checked={storage === 'local'} onChange={() => setStorage('local')} />
            Store on this device
          </label>
          <label>
            <input type="radio" checked={storage === 'session'} onChange={() => setStorage('session')} />
            Delete when browser closes
          </label>
        </div>
        <button type="submit" className="primary" disabled={busy || key.trim().length < MIN_ACCESS_KEY_CHARS}>
          {busy ? 'Verifying…' : 'Verify and save'}
        </button>
      </form>
      {msg && <p className={`notice ${msg.kind}`}>{msg.text}</p>}
    </fieldset>
  );
}

function PrivacySettings({ settings, update, onClearHistory }) {
  const [confirmClear, setConfirmClear] = useState(false);
  return (
    <fieldset className="box">
      <legend>Privacy and data limits</legend>
      <label className="check">
        <input type="checkbox" checked={settings.allowAiData} onChange={(e) => update({ allowAiData: e.target.checked })} />
        Allow sending table data to the AI assistant (our server, Groq and Tavily web search)
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={settings.askEveryTime}
          disabled={!settings.allowAiData}
          onChange={(e) => update({ askEveryTime: e.target.checked })}
        />
        Ask for confirmation before every data send
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={settings.excludeIdColumns}
          disabled={!settings.allowAiData}
          onChange={(e) => update({ excludeIdColumns: e.target.checked })}
        />
        Do not send sample name / ID columns (e.g. the "A:PRID…" genotype column)
      </label>
      <label className="field">
        <span className="field-label value-label">
          <span>Max data sent to AI</span>
          <span className="value">
            {settings.maxAttachmentChars.toLocaleString('en-US')} chars · ~
            {formatTokens(estimateTokens('x'.repeat(settings.maxAttachmentChars)))} tokens
          </span>
        </span>
        <input
          type="range"
          min={LIMITS.MIN_MAX_ATTACHMENT_CHARS}
          max={LIMITS.HARD_MAX_ATTACHMENT_CHARS}
          step="1000"
          value={settings.maxAttachmentChars}
          onChange={(e) => update({ maxAttachmentChars: Number(e.target.value) })}
        />
      </label>
      {settings.maxAttachmentChars > LIMITS.DEFAULT_MAX_ATTACHMENT_CHARS && (
        <p className="hint warn">
          Larger tables use more of the AI quota. If the main AI service is unavailable, the backup service
          may receive only the first part of the table.
        </p>
      )}
      <label className="check">
        <input type="checkbox" checked={settings.saveHistory} onChange={(e) => update({ saveHistory: e.target.checked })} />
        Save chat history on this device
      </label>
      {confirmClear ? (
        <div className="row-actions" role="alertdialog" aria-label="Delete history">
          <span>Permanently delete all chats?</span>
          <button
            type="button"
            className="danger"
            onClick={() => {
              onClearHistory();
              setConfirmClear(false);
            }}
          >
            Yes, delete
          </button>
          <button type="button" onClick={() => setConfirmClear(false)}>
            Cancel
          </button>
        </div>
      ) : (
        <button type="button" className="danger" onClick={() => setConfirmClear(true)}>
          Delete all chat history
        </button>
      )}
    </fieldset>
  );
}

function AppearanceSettings({ settings, update }) {
  return (
    <fieldset className="box">
      <legend>Appearance</legend>
      <div className="row-actions">
        <span className="field-label spacer">Text size</span>
        {settings.textSize !== DEFAULT_SETTINGS.textSize && (
          <button type="button" className="link" onClick={() => update({ textSize: DEFAULT_SETTINGS.textSize })}>
            Reset to default
          </button>
        )}
      </div>
      <TextSizePicker value={settings.textSize} onChange={(textSize) => update({ textSize })} />
      <p className="hint">Also available from the A− / A+ buttons at the top of the panel.</p>
    </fieldset>
  );
}

// İki filtrenin eşikleri: HPO sekmesi (hpoMinQuality / hpoMinIc) ve Disease sekmesi (diseaseMinQuality / diseaseMinIc).
function HpoSettings({ settings, update, title = 'HPO filter', qualityKey = 'hpoMinQuality', icKey = 'hpoMinIc', tabName = 'HPO' }) {
  const changed = settings[qualityKey] !== DEFAULT_SETTINGS[qualityKey] || settings[icKey] !== DEFAULT_SETTINGS[icKey];
  const quality = HPO_THRESHOLD_RANGES[qualityKey];
  const ic = HPO_THRESHOLD_RANGES[icKey];

  return (
    <fieldset className="box">
      <legend>{title}</legend>
      <p className="hint">Used by the {tabName} tab.</p>
      <label className="field">
        <span className="field-label value-label">
          <span>Minimum match quality</span>
          <span className="value">{settings[qualityKey].toFixed(2)}</span>
        </span>
        <input
          type="range"
          min={quality.min}
          max={quality.max}
          step={quality.step}
          aria-label={`${title}: minimum match quality`}
          value={settings[qualityKey]}
          onChange={(e) => update({ [qualityKey]: Number(e.target.value) })}
        />
      </label>
      <p className="hint">
        A patient term counts as matched when the shared phenotype is at least this specific. 1.00 accepts only exact
        matches; lower values also accept broader, related phenotypes.
      </p>
      <label className="field">
        <span className="field-label value-label">
          <span>Minimum term specificity (IC)</span>
          <span className="value">{settings[icKey].toFixed(1)}</span>
        </span>
        <input
          type="range"
          min={ic.min}
          max={ic.max}
          step={ic.step}
          aria-label={`${title}: minimum term specificity`}
          value={settings[icKey]}
          onChange={(e) => update({ [icKey]: Number(e.target.value) })}
        />
      </label>
      <p className="hint">Patient terms less specific than this are skipped as too general.</p>
      <div className="row-actions">
        <span className="hint spacer">Changes apply the next time you click “Filter variants”.</span>
        {changed && (
          <button
            type="button"
            className="link"
            onClick={() => update({ [qualityKey]: DEFAULT_SETTINGS[qualityKey], [icKey]: DEFAULT_SETTINGS[icKey] })}
          >
            Reset to default (0.30 / 0.5)
          </button>
        )}
      </div>
    </fieldset>
  );
}

export default function SettingsView({ settings, update, onClearHistory }) {
  return (
    <div className="settings-view">
      <AppearanceSettings settings={settings} update={update} />
      <HpoSettings settings={settings} update={update} />
      <HpoSettings
        settings={settings}
        update={update}
        title="HPO disease filter"
        qualityKey="diseaseMinQuality"
        icKey="diseaseMinIc"
        tabName="Disease"
      />
      <AccessKeyForm />
      <PrivacySettings settings={settings} update={update} onClearHistory={onClearHistory} />
    </div>
  );
}
