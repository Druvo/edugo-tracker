(function () {
  var root = document.documentElement;
  root.classList.add("js");  // the phone menu only folds away when this script is there to open it
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-menu-toggle]");
    if (!button) return;
    var open = button.closest(".side").classList.toggle("open");
    button.setAttribute("aria-expanded", open ? "true" : "false");
  });
  var saved = null;
  try { saved = localStorage.getItem("theme"); } catch (e) {}
  if (saved === "light" || saved === "dark") root.dataset.theme = saved;  // else the site's default stays
  document.addEventListener("click", function (event) {
    if (!event.target.closest || !event.target.closest("[data-theme-toggle]")) return;
    root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
  });
})();
