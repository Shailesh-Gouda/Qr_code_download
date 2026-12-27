function byId(id) {
  return document.getElementById(id);
}

function setAuthTab(mode) {
  const loginTab = byId('tabLogin');
  const signupTab = byId('tabSignup');
  const loginPanel = document.querySelector('[data-auth-panel="login"]');
  const signupPanel = document.querySelector('[data-auth-panel="signup"]');

  const isSignup = mode === 'signup';
  loginTab?.classList.toggle('is-active', !isSignup);
  signupTab?.classList.toggle('is-active', isSignup);
  loginPanel?.classList.toggle('hidden', isSignup);
  signupPanel?.classList.toggle('hidden', !isSignup);

  setTimeout(() => {
    if (isSignup) byId('signupUsername')?.focus();
    else byId('loginUsername')?.focus();
  }, 0);
}

const COLOR_PRESETS = {
  default: { fill: '#0f172a', back: '#ffffff' },
  sunset: { fill: '#4a2d16', back: '#ffe8cc' },
  mint: { fill: '#005f56', back: '#e8fff8' },
  mono: { fill: '#111111', back: '#ffffff' },
  midnight: { fill: '#17102f', back: '#f7e8a4' },
};

function showModePanel(mode) {
  document.querySelectorAll('.mode-panel').forEach((panel) => {
    panel.classList.toggle('hidden', panel.dataset.mode !== mode);
  });

  const chips = byId('socialChips');
  if (chips) {
    chips.classList.toggle('hidden', mode !== 'social');
  }

  updateWhatsappExtras();
  syncPayloadPreview();
}

function clean(input) {
  return (input || '').trim();
}

function digitsOnly(value) {
  return (value || '').replace(/\D/g, '');
}

function bindDigitLimit(id, maxDigits) {
  const el = byId(id);
  if (!el) return;
  const onInput = () => {
    el.value = digitsOnly(el.value).slice(0, maxDigits);
  };
  el.addEventListener('input', onInput);
  onInput();
}

function buildSocialPayload() {
  const platform = (byId('socialPlatform')?.value || '').toLowerCase();
  const raw = clean(byId('socialHandle')?.value || '').replace(/\s+/g, '');

  if (!platform || !raw) return '';

  if (platform === 'facebook') return `https://www.facebook.com/${raw.replace(/^@/, '')}`;
  if (platform === 'instagram') return `https://www.instagram.com/${raw.replace(/^@/, '')}`;
  if (platform === 'youtube') return `https://www.youtube.com/${raw}`;
  if (platform === 'x') return `https://x.com/${raw.replace(/^@/, '')}`;
  if (platform === 'linkedin') return `https://www.linkedin.com/in/${raw.replace(/^@/, '')}`;
  if (platform === 'telegram') return `https://t.me/${raw.replace(/^@/, '')}`;
  if (platform === 'tiktok') return raw.startsWith('@') ? `https://www.tiktok.com/${raw}` : `https://www.tiktok.com/@${raw}`;
  if (platform === 'website') return raw.startsWith('http://') || raw.startsWith('https://') ? raw : `https://${raw}`;

  if (platform === 'whatsapp') {
    const cc = digitsOnly(byId('whatsappCountry')?.value || '').slice(0, 4);
    const number = digitsOnly(raw).slice(0, 10);
    if (!number) return '';
    const merged = cc && !number.startsWith(cc) ? `${cc}${number}` : number;
    const msg = clean(byId('whatsappMessage')?.value || '');
    return msg ? `https://wa.me/${merged}?text=${encodeURIComponent(msg)}` : `https://wa.me/${merged}`;
  }

  return '';
}

function formatIcsDateTime(localValue) {
  const raw = clean(localValue);
  if (!raw) return '';
  return raw.replace(/[-:]/g, '') + '00';
}

function buildModePayload() {
  const mode = byId('modeSelect')?.value || 'custom';

  if (mode === 'custom') return clean(byId('customData')?.value || '');
  if (mode === 'social') return buildSocialPayload();

  if (mode === 'email') {
    const email = clean(byId('emailTo')?.value || '');
    if (!email) return '';
    const subject = clean(byId('emailSubject')?.value || '');
    const body = clean(byId('emailBody')?.value || '');
    const query = [];
    if (subject) query.push(`subject=${encodeURIComponent(subject)}`);
    if (body) query.push(`body=${encodeURIComponent(body)}`);
    return `mailto:${email}${query.length ? `?${query.join('&')}` : ''}`;
  }

  if (mode === 'phone') {
    const n = digitsOnly(byId('phoneNumber')?.value || '').slice(0, 10);
    return n ? `tel:${n}` : '';
  }

  if (mode === 'sms') {
    const n = digitsOnly(byId('smsNumber')?.value || '').slice(0, 10);
    if (!n) return '';
    const msg = clean(byId('smsMessage')?.value || '');
    return `sms:${n}${msg ? `?body=${encodeURIComponent(msg)}` : ''}`;
  }

  if (mode === 'wifi') {
    const ssid = clean(byId('wifiSsid')?.value || '').replace(/;/g, '');
    if (!ssid) return '';
    const pass = clean(byId('wifiPassword')?.value || '').replace(/;/g, '');
    const sec = (byId('wifiSecurity')?.value || 'WPA').toUpperCase();
    const hidden = byId('wifiHidden')?.checked ? 'true' : 'false';
    return `WIFI:T:${sec};S:${ssid};P:${pass};H:${hidden};;`;
  }

  if (mode === 'location') {
    const lat = clean(byId('locationLat')?.value || '');
    const lon = clean(byId('locationLon')?.value || '');
    return lat && lon ? `geo:${lat},${lon}` : '';
  }

  if (mode === 'vcard') {
    const name = clean(byId('vcardName')?.value || '');
    if (!name) return '';
    const org = clean(byId('vcardOrg')?.value || '');
    const title = clean(byId('vcardTitle')?.value || '');
    const phone = digitsOnly(byId('vcardPhone')?.value || '').slice(0, 10);
    const email = clean(byId('vcardEmail')?.value || '');
    const website = clean(byId('vcardWebsite')?.value || '');
    const address = clean(byId('vcardAddress')?.value || '');

    const lines = ['BEGIN:VCARD', 'VERSION:3.0', `FN:${name}`];
    if (org) lines.push(`ORG:${org}`);
    if (title) lines.push(`TITLE:${title}`);
    if (phone) lines.push(`TEL;TYPE=CELL:${phone}`);
    if (email) lines.push(`EMAIL:${email}`);
    if (website) lines.push(`URL:${website}`);
    if (address) lines.push(`ADR:;;${address};;;;`);
    lines.push('END:VCARD');
    return lines.join('\n');
  }

  if (mode === 'event') {
    const title = clean(byId('eventTitle')?.value || '');
    const start = formatIcsDateTime(byId('eventStart')?.value || '');
    if (!title || !start) return '';
    const end = formatIcsDateTime(byId('eventEnd')?.value || '');
    const location = clean(byId('eventLocation')?.value || '');
    const description = clean(byId('eventDescription')?.value || '');

    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'BEGIN:VEVENT',
      `SUMMARY:${title}`,
      `DTSTART:${start}`,
    ];
    if (end) lines.push(`DTEND:${end}`);
    if (location) lines.push(`LOCATION:${location}`);
    if (description) lines.push(`DESCRIPTION:${description}`);
    lines.push('END:VEVENT', 'END:VCALENDAR');
    return lines.join('\n');
  }

  return '';
}

function syncPayloadPreview() {
  const payload = buildModePayload();
  const preview = byId('payloadPreview');
  const hidden = byId('qrPayload');
  if (preview) preview.value = payload;
  if (hidden) hidden.value = payload;
}

function updateWhatsappExtras() {
  const platform = byId('socialPlatform')?.value || 'facebook';
  const extra = byId('whatsappExtra');
  if (extra) extra.classList.toggle('hidden', platform !== 'whatsapp');

  const handle = byId('socialHandle');
  if (handle && platform === 'whatsapp') {
    handle.value = digitsOnly(handle.value).slice(0, 10);
  }
}

function bindRangeOutput(inputId, outputId, suffix = '') {
  const input = byId(inputId);
  const output = byId(outputId);
  if (!input || !output) return;
  const sync = () => {
    output.textContent = `${input.value}${suffix}`;
  };
  sync();
  input.addEventListener('input', sync);
}

function applyColorPreset(name) {
  const preset = COLOR_PRESETS[name] || COLOR_PRESETS.default;
  const fill = byId('fillColor');
  const back = byId('backColor');
  if (fill) fill.value = preset.fill;
  if (back) back.value = preset.back;
}

function readHistory() {
  try {
    return JSON.parse(localStorage.getItem('qr_history') || '[]');
  } catch (e) {
    return [];
  }
}

function writeHistory(items) {
  localStorage.setItem('qr_history', JSON.stringify(items.slice(0, 8)));
}

function addHistory(payload) {
  const cleanPayload = clean(payload);
  if (!cleanPayload) return;
  const current = readHistory().filter((item) => item !== cleanPayload);
  current.unshift(cleanPayload);
  writeHistory(current);
  renderHistory();
}

function renderHistory() {
  const list = byId('historyList');
  if (!list) return;
  const items = readHistory();
  list.innerHTML = '';

  if (!items.length) {
    const li = document.createElement('li');
    li.textContent = 'No recent payloads yet.';
    li.className = 'history-empty';
    list.appendChild(li);
    return;
  }

  items.forEach((item) => {
    const li = document.createElement('li');
    const text = document.createElement('button');
    text.type = 'button';
    text.className = 'history-item';
    text.textContent = item.length > 72 ? `${item.slice(0, 72)}...` : item;
    text.title = item;
    text.addEventListener('click', () => {
      const mode = byId('modeSelect');
      if (mode) {
        mode.value = 'custom';
        showModePanel('custom');
      }
      const custom = byId('customData');
      if (custom) custom.value = item;
      syncPayloadPreview();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    li.appendChild(text);
    list.appendChild(li);
  });
}

function copyPayloadToClipboard() {
  const text = byId('payloadPreview')?.value || '';
  if (!text.trim()) return;

  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => {
      alert('Payload copied to clipboard.');
    });
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const tabLogin = byId('tabLogin');
  const tabSignup = byId('tabSignup');

  tabLogin?.addEventListener('click', () => setAuthTab('login'));
  tabSignup?.addEventListener('click', () => setAuthTab('signup'));

  if (document.body.dataset.authTab === 'signup') {
    setAuthTab('signup');
  } else {
    setAuthTab('login');
  }

  const mode = byId('modeSelect');
  if (mode) {
    showModePanel(mode.value);
    mode.addEventListener('change', (e) => showModePanel(e.target.value));
  }

  document.querySelectorAll('input,textarea,select').forEach((el) => {
    el.addEventListener('input', syncPayloadPreview);
    el.addEventListener('change', syncPayloadPreview);
  });

  byId('socialPlatform')?.addEventListener('change', updateWhatsappExtras);
  byId('socialHandle')?.addEventListener('input', () => {
    if ((byId('socialPlatform')?.value || '').toLowerCase() === 'whatsapp') {
      const handle = byId('socialHandle');
      if (handle) handle.value = digitsOnly(handle.value).slice(0, 10);
    }
  });

  bindDigitLimit('whatsappCountry', 4);
  bindDigitLimit('phoneNumber', 10);
  bindDigitLimit('smsNumber', 10);
  bindDigitLimit('vcardPhone', 10);

  document.querySelectorAll('#socialChips button').forEach((btn) => {
    btn.addEventListener('click', () => {
      byId('modeSelect').value = 'social';
      byId('socialPlatform').value = btn.dataset.platform || 'facebook';
      showModePanel('social');
      syncPayloadPreview();
    });
  });

  byId('colorPreset')?.addEventListener('change', (e) => {
    applyColorPreset(e.target.value);
  });

  byId('copyPayload')?.addEventListener('click', copyPayloadToClipboard);

  byId('clearHistory')?.addEventListener('click', () => {
    writeHistory([]);
    renderHistory();
  });

  bindRangeOutput('boxSize', 'boxSizeValue');
  bindRangeOutput('border', 'borderValue');
  bindRangeOutput('logoScale', 'logoScaleValue', '%');

  const form = byId('qrForm');
  form?.addEventListener('submit', (e) => {
    syncPayloadPreview();
    const payload = clean(byId('qrPayload')?.value || '');
    if (!payload) {
      e.preventDefault();
      alert('Please enter valid content before generating the QR code.');
      return;
    }
    addHistory(payload);
  });

  const encoded = clean(byId('encodedContent')?.value || '');
  if (encoded) {
    addHistory(encoded);
  }

  renderHistory();
  syncPayloadPreview();
});

document.addEventListener('DOMContentLoaded', () => {
  byId('themeBtn')?.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('theme', next); } catch (e) {}
  });
  document.querySelectorAll('.hex').forEach((hex) => hex.addEventListener('click', () => {
    byId('modeSelect').value = hex.dataset.go;
    showModePanel(hex.dataset.go);
    byId('builder').scrollIntoView();
  }));
});
