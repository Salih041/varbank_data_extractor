// "Her gönderimde onay sor" ayarı açıksa, tablo verisi gitmeden önce ne gönderileceğini gösterir.

import { useEffect, useRef, useState } from 'react';
import { formatTokens } from '../../shared/tokens.js';

const PREVIEW_CHARS = 6000;

export default function ConsentDialog({ attachment, onConfirm, onCancel }) {
  const [remember, setRemember] = useState(false);
  const confirmRef = useRef(null);

  useEffect(() => {
    confirmRef.current?.focus();
    const onKey = (e) => e.key === 'Escape' && onCancel();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);

  const a = attachment;
  return (
    <div className="overlay">
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="consent-title">
        <h2 id="consent-title">Send table data?</h2>
        <p>The data below will be sent with your message to the AI assistant.</p>
        <ul className="facts">
          <li>Table: {a.caption}{a.tab ? ` (${a.tab})` : ''}</li>
          <li>
            Rows: {a.includedRows}
            {a.includedRows < a.rowCount ? ` / ${a.rowCount} (truncated due to the size limit)` : ''}
          </li>
          <li>Columns: {a.columns.length}</li>
          {a.patientTermCount > 0 && <li>Patient HPO terms: {a.patientTermCount}</li>}
          <li>
            Size: {a.charCount.toLocaleString('en-US')} characters (~{formatTokens(a.tokens)} token)
          </li>
        </ul>
        <details>
          <summary>Show the full text to be sent</summary>
          <pre className="payload">
            {a.text.slice(0, PREVIEW_CHARS)}
            {a.text.length > PREVIEW_CHARS ? `\n… (+${(a.text.length - PREVIEW_CHARS).toLocaleString('en-US')} characters)` : ''}
          </pre>
        </details>
        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Don't ask again in this chat
        </label>
        <div className="row-actions end">
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="primary" ref={confirmRef} onClick={() => onConfirm(remember)}>
            Confirm and send
          </button>
        </div>
      </div>
    </div>
  );
}
