document.addEventListener("click", event => {
  const selectButton = event.target.closest("[data-select-suggested]");
  if (selectButton) {
    event.preventDefault();
    const eligibleCheckboxes = document.querySelectorAll(
      ".recipient-panel .recipient-check.eligible-check"
    );
    eligibleCheckboxes.forEach(input => {
      input.checked = true;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    selectButton.textContent = eligibleCheckboxes.length
      ? `Selected ${eligibleCheckboxes.length} eligible students`
      : "No eligible students in this view";
  }

  const confirmButton = event.target.closest("[data-confirm]");
  if (confirmButton && !window.confirm(confirmButton.dataset.confirm)) {
    event.preventDefault();
  }

  if (event.target.closest(".flash button")) {
    event.target.closest(".flash").remove();
  }

  if (event.target.closest(".mobile-menu")) {
    document.querySelector(".sidebar")?.classList.toggle("open");
  }
});

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) window.lucide.createIcons();
});
