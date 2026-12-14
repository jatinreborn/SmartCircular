function sortRecipientRows() {
  const body = document.querySelector(".recipient-panel tbody");
  if (!body) return;

  const rows = Array.from(body.querySelectorAll("tr")).filter(row =>
    row.querySelector(".recipient-check")
  );
  rows.forEach(row => {
    row.classList.toggle("is-selected", row.querySelector(".recipient-check").checked);
  });
  rows.sort((a, b) => {
    const aSelected = a.querySelector(".recipient-check").checked;
    const bSelected = b.querySelector(".recipient-check").checked;
    return Number(bSelected) - Number(aSelected);
  });
  rows.forEach(row => body.appendChild(row));
}

document.addEventListener("click", event => {
  const target = event.target instanceof Element ? event.target : event.target.parentElement;
  if (!target) return;

  const selectButton = target.closest("[data-select-suggested]");
  if (selectButton) {
    event.preventDefault();
    const eligibleCheckboxes = document.querySelectorAll(
      ".recipient-panel .recipient-check.eligible-check"
    );
    eligibleCheckboxes.forEach(input => {
      input.checked = true;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    sortRecipientRows();
    selectButton.textContent = eligibleCheckboxes.length
      ? `Selected ${eligibleCheckboxes.length} eligible students`
      : "No eligible students in this view";
  }

  const confirmButton = target.closest("[data-confirm]");
  if (confirmButton && !window.confirm(confirmButton.dataset.confirm)) {
    event.preventDefault();
  }

  const flashButton = target.closest(".flash button");
  if (flashButton) flashButton.closest(".flash")?.remove();

  if (target.closest(".mobile-menu")) {
    document.querySelector(".sidebar")?.classList.toggle("open");
  }
});

document.addEventListener("submit", event => {
  const form = event.target.closest("[data-busy-form]");
  if (!form) return;
  const button = form.querySelector('button[type="submit"]');
  if (!button || button.disabled) return;
  button.disabled = true;
  button.classList.add("is-loading");
  button.dataset.originalLabel = button.textContent.trim();
  button.textContent = form.dataset.busyLabel || "Working…";
});

document.addEventListener("change", event => {
  if (event.target.matches(".recipient-panel .recipient-check")) {
    sortRecipientRows();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide?.createIcons) window.lucide.createIcons();
  sortRecipientRows();
});

document.addEventListener("DOMContentLoaded", () => {
  const enabled = document.getElementById("cgpa-enabled");
  const slider = document.getElementById("minimum-cgpa");
  const output = document.getElementById("cgpa-value");
  if (!enabled || !slider || !output) return;
  const refreshCgpa = () => {
    slider.disabled = !enabled.checked;
    output.textContent = enabled.checked ? Number(slider.value).toFixed(1) : "No minimum";
  };
  enabled.addEventListener("change", refreshCgpa);
  slider.addEventListener("input", refreshCgpa);
  refreshCgpa();
});
