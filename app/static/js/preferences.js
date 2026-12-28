// Apply saved appearance before CSS loads. Restricted storage still allows in-page changes.
const preferences = {
  read(key, fallback) {
    try { return localStorage.getItem('sc-' + key) || fallback; }
    catch { return fallback; }
  },
  set(key, value) {
    document.documentElement.dataset[key] = value;
    if (key === 'theme') applyPalette();
    try { localStorage.setItem('sc-' + key, value); } catch {}
  }
};
for (const [key, fallback] of Object.entries({theme: 'system', rail: 'open', layout: 'cards'})) {
  document.documentElement.dataset[key] = preferences.read(key, fallback);
}

const prefersDark = matchMedia('(prefers-color-scheme: dark)');
function applyPalette() {
  const data = document.documentElement.dataset;
  data.palette = data.theme === 'system' ? (prefersDark.matches ? 'dark' : 'light') : data.theme;
}
applyPalette();
prefersDark.addEventListener('change', applyPalette);
