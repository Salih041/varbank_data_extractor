// Ayarlar (erişim anahtarı formu, sadeleşen ayarlar) ve konuşma silmenin sunucuya iletilmesi.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { MSG } from '../src/shared/messages.js';
import { normalize } from '../src/sidepanel/state/settings.js';
import { useConversations } from '../src/sidepanel/state/conversations.js';
import SettingsView from '../src/sidepanel/settings/SettingsView.jsx';

function fakeArea() {
  const data = {};
  return {
    data,
    get: async (key) => (key === null ? { ...data } : key in data ? { [key]: data[key] } : {}),
    set: async (obj) => Object.assign(data, obj),
    remove: async (keys) => [].concat(keys).forEach((k) => delete data[k]),
  };
}

let sendMessage;
let local;
beforeEach(() => {
  local = fakeArea();
  sendMessage = vi.fn(async (msg) => {
    if (msg.type === MSG.GET_KEY_STATUS) return { ok: true, hasKey: false, last4: null, storage: null };
    if (msg.type === MSG.SET_ACCESS_KEY)
      return msg.key === 'varbank-kedi-2026'
        ? { ok: true, hasKey: true, last4: '2026', storage: 'local' }
        : { ok: false, error: 'BAD_ACCESS_KEY' };
    return { ok: true };
  });
  vi.stubGlobal('chrome', { storage: { local }, runtime: { sendMessage } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const sentOfType = (type) => sendMessage.mock.calls.map(([m]) => m).filter((m) => m.type === type);

describe('ayarlar', () => {
  it('eski sürümden kalan model/temperature alanlarını atar', () => {
    const s = normalize({ model: 'llama', temperature: 0.7, contextWindow: 8000, textSize: 'lg' });
    expect(s).not.toHaveProperty('model');
    expect(s).not.toHaveProperty('temperature');
    expect(s).not.toHaveProperty('contextWindow');
    expect(s.textSize).toBe('lg');
  });

  it('tablo sınırı varsayılanı 60.000; eski varsayılanlar (40.000, 12.000) yeniye çekilir', () => {
    expect(normalize({}).maxAttachmentChars).toBe(60_000);
    expect(normalize({ maxAttachmentChars: 40_000 }).maxAttachmentChars).toBe(60_000);
    expect(normalize({ settingsVersion: 3, maxAttachmentChars: 12_000 }).maxAttachmentChars).toBe(60_000);
    // Kullanıcının elle seçtiği değer korunur; en fazla 120.000.
    expect(normalize({ settingsVersion: 3, maxAttachmentChars: 14_000 }).maxAttachmentChars).toBe(14_000);
    expect(normalize({ settingsVersion: 4, maxAttachmentChars: 12_000 }).maxAttachmentChars).toBe(12_000);
    expect(normalize({ maxAttachmentChars: 500_000 }).maxAttachmentChars).toBe(120_000);
  });
});

describe('veri gönderimi ayarları', () => {
  it('varsayılan: gönderim açık, onay ve kimlik sütunu çıkarma kapalı', () => {
    expect(normalize({})).toMatchObject({ allowAiData: true, askEveryTime: false, excludeIdColumns: false });
  });

  it('eski sürümün kapalı gönderim/açık onay ayarı yeni varsayılana geçer, yeni sürümde seçim korunur', () => {
    expect(normalize({ settingsVersion: 2, allowAiData: false, askEveryTime: true })).toMatchObject({
      allowAiData: true,
      askEveryTime: false,
    });
    expect(normalize({ settingsVersion: 3, allowAiData: false, askEveryTime: true })).toMatchObject({
      allowAiData: false,
      askEveryTime: true,
    });
  });
});

describe('erişim anahtarı formu', () => {
  function renderSettings() {
    render(<SettingsView settings={normalize({})} update={() => {}} onClearHistory={() => {}} />);
    return screen.getByLabelText('Access key');
  }

  it('model seçimi ve Groq anahtarı alanı artık yok', () => {
    renderSettings();
    expect(screen.queryByText(/Groq API key/)).toBeNull();
    expect(screen.queryByText('Load models')).toBeNull();
    expect(screen.queryByText('Temperature')).toBeNull();
  });

  it('12 karakterden kısa anahtarla kaydet düğmesi kapalı', () => {
    const input = renderSettings();
    fireEvent.change(input, { target: { value: 'short' } });
    expect(screen.getByText('Verify and save').disabled).toBe(true);
  });

  it('doğru anahtar doğrulanıp kaydedilir', async () => {
    const input = renderSettings();
    fireEvent.change(input, { target: { value: 'varbank-kedi-2026' } });
    fireEvent.click(screen.getByText('Verify and save'));

    await screen.findByText('Access key verified and saved.');
    expect(sentOfType(MSG.SET_ACCESS_KEY)[0]).toMatchObject({ key: 'varbank-kedi-2026', storage: 'local' });
    expect(screen.getByText('••••2026')).toBeTruthy();
    expect(input.value).toBe(''); // anahtar arayüzde kalmaz
  });

  it('yanlış anahtarda hata gösterir', async () => {
    const input = renderSettings();
    fireEvent.change(input, { target: { value: 'wrong-key-123456' } });
    fireEvent.click(screen.getByText('Verify and save'));
    await screen.findByText('The access key is not valid.');
  });
});

describe('konuşma silme', () => {
  async function storeWithTwoChats() {
    local.data.conv_index = [{ id: 'a' }, { id: 'b' }];
    local.data['conv:a'] = { id: 'a', title: 'A', messages: [{ role: 'user', content: 'x' }] };
    local.data['conv:b'] = { id: 'b', title: 'B', messages: [{ role: 'user', content: 'y' }] };
    const { result } = renderHook(() => useConversations(true));
    await waitFor(() => expect(result.current.current).not.toBeNull());
    return result;
  }

  it('silinen konuşma sunucudan da silinir', async () => {
    const result = await storeWithTwoChats();
    await act(() => result.current.remove('b'));
    expect(sentOfType(MSG.DELETE_THREAD)).toEqual([{ type: MSG.DELETE_THREAD, threadId: 'b' }]);
    expect(local.data['conv:b']).toBeUndefined();
  });

  it('tüm geçmiş silinince hepsi sunucudan da silinir', async () => {
    const result = await storeWithTwoChats();
    await act(() => result.current.removeAll());
    expect(sentOfType(MSG.DELETE_THREAD).map((m) => m.threadId).sort()).toEqual(['a', 'b']);
  });

  it('yeni konuşmanın kimliği sunucu için geçerli bir UUID', () => {
    const { result } = renderHook(() => useConversations(false));
    return waitFor(() => expect(result.current.current?.id).toMatch(/^[0-9a-f-]{36}$/));
  });
});

describe('HPO filtresi ayarları', () => {
  it('varsayılanlar 0,3 ve 0,5; aralık dışı ve bozuk değerler düzeltilir', () => {
    expect(normalize({})).toMatchObject({ hpoMinQuality: 0.3, hpoMinIc: 0.5 });
    expect(normalize({ hpoMinQuality: 0.7, hpoMinIc: 1.2 })).toMatchObject({ hpoMinQuality: 0.7, hpoMinIc: 1.2 });
    expect(normalize({ hpoMinQuality: 5, hpoMinIc: -1 })).toMatchObject({ hpoMinQuality: 1, hpoMinIc: 0 });
    expect(normalize({ hpoMinQuality: 'abc', hpoMinIc: null })).toMatchObject({ hpoMinQuality: 0.3, hpoMinIc: 0 });
  });

  it('kaydırıcılar ayarı günceller, varsayılana dön düğmesi değişiklik varsa görünür', () => {
    const update = vi.fn();
    const { rerender } = render(<SettingsView settings={normalize({})} update={update} onClearHistory={() => {}} />);
    expect(screen.queryByRole('button', { name: /Reset to default \(0.30/ })).toBeNull();

    fireEvent.change(screen.getByLabelText('HPO filter: minimum match quality'), { target: { value: '0.5' } });
    expect(update).toHaveBeenCalledWith({ hpoMinQuality: 0.5 });

    rerender(<SettingsView settings={normalize({ hpoMinQuality: 0.5 })} update={update} onClearHistory={() => {}} />);
    fireEvent.click(screen.getByRole('button', { name: /Reset to default \(0.30/ }));
    expect(update).toHaveBeenLastCalledWith({ hpoMinQuality: 0.3, hpoMinIc: 0.5 });
  });

  it('Disease sekmesinin eşikleri ayrı ayarlanır', () => {
    expect(normalize({})).toMatchObject({ diseaseMinQuality: 0.3, diseaseMinIc: 0.5 });
    expect(normalize({ diseaseMinIc: 9 })).toMatchObject({ diseaseMinIc: 5, hpoMinIc: 0.5 });

    const update = vi.fn();
    render(<SettingsView settings={normalize({})} update={update} onClearHistory={() => {}} />);
    fireEvent.change(screen.getByLabelText('HPO disease filter: minimum term specificity'), { target: { value: '1.5' } });
    expect(update).toHaveBeenCalledWith({ diseaseMinIc: 1.5 });
  });
});
