(function () {
  "use strict";
  document.documentElement.classList.add("js");
  function start() {
    var page = document.querySelector(".page");
    if (!page) return;
    requestAnimationFrame(function () { page.classList.add("is-on"); });
  }
  if (document.readyState !== "loading") start();
  else document.addEventListener("DOMContentLoaded", start);
})();
