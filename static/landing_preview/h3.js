/* 세이브링 상황판 시안 H3 — 합성 40가구 집 마커 배치·카운트업 */
(function () {
  "use strict";
  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  root.classList.add("js");
  var NS = "http://www.w3.org/2000/svg";

  // 합성 훈련 상태 (현 상황판 숫자와 일치: 도움 요청 7 · 대피 시작 13 · 그 외 응답 4 · 미응답 16 · 도착 확인 1)
  var HELP = [6, 11, 16, 21, 26, 31, 36];
  var NONE = [2, 3, 5, 7, 9, 10, 12, 14, 15, 18, 20, 24, 28, 33, 38, 40];
  var RESP = [4, 19, 29, 35];
  var ARRIVED = [39];
  var CALLING = [2, 18, 33];
  var LABEL = { help: "도움 요청", none: "미응답·연결 실패", resp: "전화 응답", evac: "대피 시작 응답" };

  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function has(list, n) { return list.indexOf(n) !== -1; }
  function jitter(i) { var x = Math.sin(i * 12.9898) * 43758.5453; return x - Math.floor(x); }

  function buildHouses() {
    var road = document.getElementById("road");
    var layer = document.getElementById("houses");
    if (!road || !layer) return;
    var L = road.getTotalLength();
    var narrow = window.matchMedia && window.matchMedia("(max-width: 900px)").matches;
    if (narrow) document.getElementById("field").setAttribute("viewBox", "15 70 990 660");
    if (narrow) { var sl = document.querySelector(".shelter .maplabel"); if (sl) { sl.setAttribute("x", "-26"); sl.setAttribute("text-anchor", "end"); } }
    var sc = narrow ? " scale(1.6)" : "";
    for (var i = 0; i < 40; i++) {
      var n = i + 1;
      var t = 0.03 + 0.9 * (i / 39);
      var p = road.getPointAtLength(t * L);
      var q = road.getPointAtLength(Math.min(L, t * L + 1));
      var dx = q.x - p.x, dy = q.y - p.y, len = Math.sqrt(dx * dx + dy * dy) || 1;
      var side = i % 2 ? 1 : -1;
      var off = 20 + jitter(n) * 26;
      var x = p.x + (-dy / len) * off * side;
      var y = p.y + (dx / len) * off * side + 6;
      var st = has(HELP, n) ? "help" : has(NONE, n) ? "none" : has(RESP, n) ? "resp" : "evac";
      var cls = "hs hs--" + st + (has(CALLING, n) ? " hs--call" : "") + (has(ARRIVED, n) ? " hs--arr" : "");
      var g = el("g", { "class": cls, transform: "translate(" + x.toFixed(1) + " " + y.toFixed(1) + ")" + sc }, layer);
      var id = ("00" + n).slice(-3);
      el("title", {}, g).textContent = "훈련주민 " + id + " · " + LABEL[st] + (has(ARRIVED, n) ? " · 도착 확인" : "") + (has(CALLING, n) ? " · 재확인 전화 중" : "");
      if (st === "help" || st === "evac") el("circle", { "class": "hs__glow", cx: 0, cy: -6, r: st === "help" ? 26 : 18, fill: st === "help" ? "url(#h3-coral)" : "url(#h3-warm)" }, g);
      if (has(CALLING, n)) {
        el("circle", { "class": "hs__ring", cx: 0, cy: -6, r: 12 }, g);
        var r2 = el("circle", { "class": "hs__ring", cx: 0, cy: -6, r: 12 }, g);
        r2.style.animationDelay = "1.6s";
      }
      el("path", { "class": "hs__body", d: "M-7 0V-9L0-15 7-9V0Z" }, g);
      var w = el("rect", { "class": "hs__win", x: -2.5, y: -7.5, width: 5, height: 4.5, rx: .6 }, g);
      if (has(ARRIVED, n)) {
        var a = el("path", { "class": "hs__arr", d: "M-4-23l3 3 5-6" }, g);
        a.style.animationDelay = "4.4s";
      }
      g.style.animationDelay = (1.6 + i * 0.035).toFixed(2) + "s";
      w.style.animationDelay = (2.8 + jitter(n + 7) * 1.4).toFixed(2) + "s";
      var glow = g.querySelector(".hs__glow");
      if (glow) glow.style.animationDelay = (3.1 + jitter(n + 7) * 1.4).toFixed(2) + "s, " + (5 + jitter(n) * 3).toFixed(2) + "s";
    }
  }

  function countUp() {
    var nums = document.querySelectorAll(".num");
    Array.prototype.forEach.call(nums, function (b) {
      var to = parseInt(b.getAttribute("data-to"), 10) || 0;
      b.textContent = "0";
      var start = null, ms = 1400, wait = 500;
      function step(ts) {
        if (start === null) start = ts + wait;
        var p = Math.max(0, Math.min(1, (ts - start) / ms));
        b.textContent = String(Math.round(to * (1 - Math.pow(1 - p, 3))));
        if (p < 1) requestAnimationFrame(step);
      }
      requestAnimationFrame(step);
    });
  }

  var started = false;
  function go() {
    if (started) return;
    started = true;
    root.classList.add("go");
    if (!reduce) countUp();
  }
  function init() {
    buildHouses();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(go);
    setTimeout(go, 1000);
  }
  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
