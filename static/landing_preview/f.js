/* 세이브링 랜딩 시안 F — 글꼴이 준비된 뒤 등장 애니메이션 시작 */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.add("js");
  var started = false;
  function go() { if (!started) { started = true; root.classList.add("go"); } }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(go);
  setTimeout(go, 1200);
})();
