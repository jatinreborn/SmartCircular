document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) window.lucide.createIcons();
  document.querySelectorAll(".flash button").forEach(button => button.addEventListener("click", () => button.parentElement.remove()));
  document.querySelector("[data-select-suggested]")?.addEventListener("click", () => {
    document.querySelectorAll(".eligible-check").forEach(input => { input.checked = true; });
  });
  document.querySelectorAll("[data-confirm]").forEach(button => button.addEventListener("click", event => {
    if (!window.confirm(button.dataset.confirm)) event.preventDefault();
  }));
  const sidebar = document.querySelector(".sidebar");
  document.querySelector(".mobile-menu")?.addEventListener("click", () => sidebar.classList.toggle("open"));
});
