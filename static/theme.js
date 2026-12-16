(function () {
  var root = document.documentElement;
  try { root.dataset.theme = localStorage.getItem("theme") || "light"; } catch (e) { root.dataset.theme = "light"; }
  document.addEventListener("click", function (event) {
    if (!event.target || event.target.id !== "theme") return;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
  });
})();
