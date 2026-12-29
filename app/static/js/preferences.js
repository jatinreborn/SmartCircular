// Apply saved appearance before CSS loads. Restricted storage still allows in-page changes.
const preferences = {
  read(key, fallback) {
    try { return localStorage.getItem('sc-' + key) || fallback; }
    catch { return fallback; }
  },
  set(key, value) {
    document.documentElement.dataset[key] = value;
    if (key === 'theme') applyPalette();
    if (key === 'records') {
      document.cookie = 'sc-records=' + value + '; Path=/; SameSite=Lax; Max-Age=' + (value === 'default' ? 0 : 31536000);
    } else {
      try { localStorage.setItem('sc-' + key, value); } catch {}
    }
    document.dispatchEvent(new Event('preferencechange'));
  }
};
const defaults = {theme:'system', rail:'open', layout:document.currentScript.dataset.defaultLayout, motion:'system', records:'default'};
for (const [key, fallback] of Object.entries(defaults)) {
  document.documentElement.dataset[key] = key === 'records'
    ? document.cookie.match(/(?:^|; )sc-records=(10|25|50|100)(?:;|$)/)?.[1] || fallback
    : preferences.read(key, fallback);
}

const prefersDark = matchMedia('(prefers-color-scheme: dark)');
function applyPalette() {
  const data = document.documentElement.dataset;
  data.palette = data.theme === 'system' ? (prefersDark.matches ? 'dark' : 'light') : data.theme;
}
applyPalette();
prefersDark.addEventListener('change', applyPalette);
