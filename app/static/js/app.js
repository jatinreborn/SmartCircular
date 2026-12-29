const root = document.documentElement;
const one = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];

for (const key of ['theme', 'layout']) {
  const buttons = all('[data-' + key + '-choice]');
  function renderChoice() {
    for (const button of buttons) {
      button.setAttribute('aria-pressed', button.dataset[key + 'Choice'] === root.dataset[key]);
    }
  }
  for (const button of buttons) {
    button.addEventListener('click', () => {
      preferences.set(key, button.dataset[key + 'Choice']);
    });
  }
  renderChoice();
  document.addEventListener('preferencechange', renderChoice);
}

if (one('[data-reset]')) {
  const fields = all('[data-pref]');
  function syncPreferences() {
    for (const field of fields) field.value = root.dataset[field.dataset.pref];
  }
  syncPreferences();
  document.addEventListener('preferencechange', syncPreferences);
  for (const field of fields) field.onchange = () => {
    preferences.set(field.dataset.pref, field.value);
    one('#pref-status').textContent = 'Preference applied.';
  };
  one('[data-reset]').onclick = () => {
    for (const [key, value] of Object.entries(defaults)) preferences.set(key, value);
    // Restore each portal's original layout until a view is explicitly selected.
    try { localStorage.removeItem('sc-layout'); } catch {}
    one('#pref-status').textContent = 'Default preferences restored.';
  };
}

function setupNavigation(sidebar) {
  const mobile = matchMedia('(max-width: 900px)');
  const collapse = one('[data-collapse]');
  const opener = one('[data-open]');
  const close = one('[data-close]');
  const backdrop = one('.backdrop');
  function updateRail() {
    const expanded = root.dataset.rail !== 'compact';
    collapse.setAttribute('aria-expanded', expanded);
    collapse.title = expanded ? 'Collapse sidebar' : 'Expand sidebar';
  }
  updateRail();
  document.addEventListener('preferencechange', updateRail);
  collapse.onclick = () => {
    preferences.set('rail', root.dataset.rail === 'compact' ? 'open' : 'compact');
  };
  function drawer(open, restore = true) {
    root.classList.toggle('drawer', open);
    sidebar.inert = mobile.matches && !open;
    one('.shell').inert = open;
    one('.skip').inert = open;
    opener.setAttribute('aria-expanded', open);
    backdrop.hidden = !open;
    if (open) close.focus();
    else if (restore) opener.focus();
  }
  drawer(false, false);
  opener.onclick = () => drawer(true);
  close.onclick = backdrop.onclick = () => drawer(false);
  mobile.addEventListener('change', () => drawer(false, false));
  document.addEventListener('keydown', event => {
    if (!root.classList.contains('drawer')) return;
    if (event.key === 'Escape') drawer(false);
    if (event.key !== 'Tab') return;
    const targets = sidebar.querySelectorAll('a,button');
    const first = targets[0], last = targets[targets.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });
}
if (one('.sidebar')) setupNavigation(one('.sidebar'));

const reveal = one('.password button');
if (reveal) reveal.onclick = () => {
  const input = one('#password');
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  reveal.setAttribute('aria-pressed', show);
  reveal.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
};

for (const dismiss of all('.flash button')) {
  dismiss.onclick = () => {
    const flash = dismiss.closest('.flash');
    flash.classList.add('leaving');
    setTimeout(() => flash.remove(), 180);
  };
}

// Confirm at form submission so Enter and pointer actions follow the same path.
const confirmBox = one('#confirm');
const busy = new Map();
let confirmed = null;
document.addEventListener('submit', event => {
  const form = event.target;
  const button = event.submitter;
  if (event.defaultPrevented || form.method !== 'post') return;
  if (busy.has(form)) return event.preventDefault();
  if (form.dataset.confirm && confirmed !== form) {
    event.preventDefault();
    one('#confirm-title').textContent = form.dataset.heading;
    one('#confirm-message').textContent = form.dataset.confirm;
    const yes = confirmBox.querySelector('[value=yes]');
    yes.textContent = form.dataset.action;
    yes.className = 'button ' + (form.dataset.tone || 'primary');
    confirmBox.returnValue = 'cancel';
    confirmBox.onclose = () => {
      if (confirmBox.returnValue !== 'yes') return;
      confirmed = form;
      form.requestSubmit(button || undefined);
      confirmed = null;
    };
    confirmBox.showModal();
    return;
  }
  // Keep the original submitter enabled so its name/value is sent with the form.
  const original = button?.innerHTML;
  busy.set(form, () => {
    form.removeAttribute('aria-busy');
    if (button) button.innerHTML = original;
  });
  form.setAttribute('aria-busy', 'true');
  if (button && form.dataset.busyLabel) button.textContent = form.dataset.busyLabel;
});
// Only offer irreversible actions once the confirmation dialog is available.
if (typeof confirmBox.showModal === 'function') {
  for (const button of all('form[data-confirm] button')) button.disabled = false;
}
window.addEventListener('pageshow', () => {
  for (const restore of busy.values()) restore();
  busy.clear();
});
