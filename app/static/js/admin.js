// Presentation only. Dates, publication and recipient permissions stay on the server.
const greeting = one('[data-greetings]');
if (greeting) {
  const hour = Number(new Intl.DateTimeFormat('en-GB', {hour:'2-digit', timeZone:'Asia/Kolkata'}).format(new Date()));
  const salutations = greeting.dataset.greetings.split('|');
  greeting.textContent = salutations[hour < 12 ? 0 : hour < 17 ? 1 : 2] + ', administrator';
}

function setupUpload(form) {
  const drop = one('.drop');
  const input = one('#circular-document');
  const selected = one('.chosen');
  const error = form.querySelector('[role=alert]');
  function showFile() {
    const file = input.files[0];
    selected.hidden = !file;
    let message = '';
    if (file) {
      const extension = '.' + file.name.split('.').pop().toLowerCase();
      if (!input.accept.split(',').includes(extension)) message = 'Unsupported file type. Choose a listed format.';
      else if (!file.size) message = 'This file is empty. Choose a different document.';
      else if (file.size > Number(input.dataset.limit)) message = 'This file exceeds the request limit. Choose a smaller document.';
      const size = file.size >= 1048576 ? (file.size / 1048576).toFixed(2) + ' MB' : Math.ceil(file.size / 1024) + ' KB';
      selected.querySelector('output').textContent = file.name + ' · ' + size;
    }
    error.textContent = message;
    error.hidden = !message;
    input.setCustomValidity(message);
  }
  input.onchange = showFile;
  drop.ondragover = event => { event.preventDefault(); drop.classList.add('dragging'); };
  drop.ondragleave = () => drop.classList.remove('dragging');
  drop.ondrop = event => {
    event.preventDefault();
    drop.classList.remove('dragging');
    if (event.dataTransfer.files.length !== 1) {
      error.hidden = false;
      error.textContent = 'Drop one document at a time.';
      return;
    }
    input.files = event.dataTransfer.files;
    showFile();
  };
  one('[data-replace]').onclick = () => input.click();
  one('[data-remove]').onclick = () => { input.value = ''; showFile(); input.focus(); };
  showFile();
}
if (one('.upload')) setupUpload(one('.upload'));

const guarded = all('form[data-guard]');
const originalValues = new Map();
function snapshot(form) {
  // Recipient rows move when checked. Ignore their order when comparing choices.
  const fields = [...new FormData(form)].filter(([key]) => key !== 'draft_version');
  return JSON.stringify(form.closest('.recipient-panel') || form.querySelector('.recipient-panel') ? fields.sort() : fields);
}
function isDirty(form) { return snapshot(form) !== originalValues.get(form); }
function warnOnLeave(event) {
  if (!guarded.some(isDirty)) return;
  event.preventDefault();
  event.returnValue = true;
}

function setupPicker(panel) {
  const boxes = all('.recipient-check');
  const outside = Number(one('.recipient-save').dataset.outside);
  function update() {
    const count = boxes.filter(box => box.checked).length;
    one('#visible-count').textContent = count;
    one('#total-count').textContent = count + outside;
    one('.recipient-save .badge').hidden = !isDirty(panel);
    const body = panel.querySelector('tbody');
    const focused = document.activeElement;
    // Batch the reorder even for hundreds of matches.
    const rows = [...boxes].sort((a,b) => Number(b.checked) - Number(a.checked));
    for (const box of rows) {
      const row = box.closest('tr');
      row.classList.toggle('is-selected', box.checked);
      body.append(row);
    }
    if (boxes.includes(focused)) {
      // Keep keyboard focus visible after a selected row moves to the top.
      focused.focus({preventScroll: !focused.matches(':focus-visible')});
    }
  }
  panel.onchange = update;
  one('[data-select-suggested]').onclick = () => {
    for (const box of boxes) if (box.classList.contains('eligible-check')) box.checked = true;
    update();
  };
  update();
}

function setupReview() {
  for (const button of all('.source button')) {
    button.onclick = () => {
      for (const control of all('.source button')) {
        const active = control === button;
        control.setAttribute('aria-pressed', active);
        const pane = document.getElementById(control.getAttribute('aria-controls'));
        pane.hidden = !active;
        const media = pane.querySelector('[data-src]');
        if (active && media && !media.src) media.src = media.dataset.src;
      }
    };
  }
  const limits = all('.limit input[type=number]');
  function checkRange() {
    const [min,max] = limits;
    max.setCustomValidity(!min.disabled && !max.disabled && min.valueAsNumber > max.valueAsNumber
      ? 'Maximum CGPA must be at least the minimum.' : '');
  }
  for (const group of all('.limit')) {
    const [enabled, slider, number] = group.querySelectorAll('input');
    enabled.onchange = () => {
      slider.disabled = number.disabled = !enabled.checked;
      if (enabled.checked && !number.value) number.value = slider.value;
      checkRange();
    };
    slider.oninput = () => { number.value = Number(slider.value).toFixed(2); checkRange(); };
    number.oninput = () => { if (number.value) slider.value = number.value; checkRange(); };
  }

  // Save an individual date without replacing the unsaved main draft or other date editors.
  for (const form of all('.candidate details form')) {
    form.onsubmit = async event => {
      event.preventDefault();
      if (one('.candidate [aria-busy]')) return;
      form.setAttribute('aria-busy', 'true');
      const submitted = new FormData(form);
      const sentValues = snapshot(form);
      const status = form.closest('.candidate').querySelector('[role=status]');
      status.textContent = 'Saving date…';
      try {
        const response = await fetch(form.action, {method:'POST', body:submitted});
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        const saved = [...page.querySelectorAll('.candidate details form')].find(item => item.action === form.action);
        if (!response.ok || !saved || !page.querySelector('.flash.success')) {
          status.textContent = page.querySelector('.flash')?.textContent.trim() || 'Could not verify the save. Check your session and try again.';
          return;
        }
        const nextVersion = saved.elements.draft_version.value;
        if (nextVersion !== new URL(response.url).searchParams.get('saved')) {
          status.textContent = 'Another edit was saved. Reload the draft before continuing.';
          return;
        }
        for (const input of all('[name=draft_version]')) input.value = nextVersion;
        const candidate = form.closest('.candidate');
        candidate.querySelector('.date-summary').replaceWith(saved.closest('.candidate').querySelector('.date-summary'));
        one('#requirements').textContent = page.querySelector('#requirements').textContent;
        one('a[href="#dates"]').textContent = page.querySelector('a[href="#dates"]').textContent;
        one('#date-progress').textContent = page.querySelector('#date-progress').textContent;
        one('#distribution [data-confirm]').dataset.confirm = page.querySelector('#distribution [data-confirm]').dataset.confirm;
        if (!page.querySelector('#dates [value="verify"]')) {
          one('#dates [value="verify"]')?.closest('form').remove();
        }
        const reject = saved.closest('.candidate').querySelector('button[value="reject"]');
        if (reject && !candidate.querySelector('button[value="reject"]')) candidate.append(reject.form);
        originalValues.set(form, sentValues);
        if (isDirty(form)) {
          status.textContent = 'Date saved. You have newer unsaved edits.';
          return;
        }
        form.closest('details').open = false;
        candidate.querySelector('summary').focus();
        status.textContent = 'Date saved.';
      } catch {
        status.textContent = 'Could not confirm the save. Check your connection and retry.';
      } finally {
        form.removeAttribute('aria-busy');
      }
    };
  }
}

for (const form of guarded) originalValues.set(form, snapshot(form));
if (one('.recipient-panel')) setupPicker(one('.recipient-panel'));
if (one('#draft')) setupReview();

if (guarded.length) {
  window.addEventListener('beforeunload', warnOnLeave);
  document.addEventListener('submit', event => {
    // Run before the common confirmation and loading handler.
    const form = event.target;
    if (form.method !== 'post' || form.closest('.candidate details')) return;
    if (one('.candidate [aria-busy]')) {
      event.preventDefault();
      window.alert('Wait for the date to finish saving.');
      return;
    }
    if (guarded.some(other => other !== form && isDirty(other))) {
      if (form.dataset.confirm || form.id === 'draft' || form.closest('#dates')) {
        event.preventDefault();
        window.alert('Save the edited date or draft separately before continuing.');
      }
      // A normal navigation, including sign out, still triggers beforeunload.
    }
  }, true);
  document.addEventListener('submit', event => {
    if (!event.defaultPrevented && guarded.includes(event.target)) {
      window.removeEventListener('beforeunload', warnOnLeave);
    }
  });
  window.addEventListener('pageshow', () => window.addEventListener('beforeunload', warnOnLeave));
}

if (one('#add-action')) {
  const rows = one('#action-rows');
  one('#add-action').onclick = () => {
    rows.append(one('#action-template').content.cloneNode(true));
    rows.lastElementChild.querySelector('[name=action_text]').focus();
  };
  rows.onclick = event => {
    const command = event.target.dataset.order;
    if (!command) return;
    const row = event.target.closest('.action-edit');
    if (command === 'remove') {
      row.remove();
      one('#add-action').focus();
      return;
    }
    if (command === 'up') row.previousElementSibling?.before(row);
    if (command === 'down') row.nextElementSibling?.after(row);
    event.target.focus();
  };
}
