(function () {
  "use strict";
  document.documentElement.classList.add("js");
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 현 상황판 합성 훈련 숫자·행 (가람마을 산불 대피 훈련)
  var URGENT = [
    { tag: "help", label: "도움 요청 · 배정 필요", name: "훈련주민 006", meta: "보행 지원 · 전화 응답 1회 · 6일 전" },
    { tag: "help", label: "도움 요청 · 배정 필요", name: "훈련주민 011", meta: "보행 지원 · 전화 응답 1회 · 6일 전" },
    { tag: "help", label: "도움 요청 · 배정 필요", name: "훈련주민 021", meta: "보행 지원 · 전화 응답 1회 · 6일 전" },
    { tag: "miss", label: "미응답 · 연결 실패", name: "훈련주민 002", meta: "안내 지원 · 연결 실패 1회 · 6일 전" },
    { tag: "miss", label: "미응답 · 연결 실패", name: "훈련주민 005", meta: "미응답 1회 · 6일 전" },
    { tag: "miss", label: "미응답 · 연결 실패", name: "훈련주민 007", meta: "안내 지원 · 연결 실패 1회 · 6일 전" }
  ];
  function row(g, label, name, id, contact, support, t) {
    return { g: g, label: label, name: name, id: id, contact: contact, support: support, t: t };
  }
  var ROWS = [
    row("help", "도움 요청 · 배정 필요", "훈련주민 006", "SIM-0006", "전화 응답", "도움 요청", "10. 12. 03:20"),
    row("help", "도움 요청 · 배정 필요", "훈련주민 011", "SIM-0011", "전화 응답", "도움 요청", "10. 12. 03:20"),
    row("help", "도움 요청 · 배정 필요", "훈련주민 021", "SIM-0021", "전화 응답", "도움 요청", "10. 12. 03:21"),
    row("help", "도움 요청 · 배정 필요", "훈련주민 026", "SIM-0026", "전화 응답", "도움 요청", "10. 12. 03:21"),
    row("help", "도움 요청 · 배정 필요", "훈련주민 031", "SIM-0031", "전화 응답", "도움 요청", "10. 12. 03:21"),
    row("help", "도움 요청 · 배정 필요", "훈련주민 036", "SIM-0036", "전화 응답", "도움 요청", "10. 12. 03:21"),
    row("miss", "미응답 · 연결 실패", "훈련주민 002", "SIM-0002", "연결 실패", "요청 없음", "10. 12. 03:21"),
    row("miss", "미응답 · 연결 실패", "훈련주민 005", "SIM-0005", "미응답", "요청 없음", "10. 12. 03:20"),
    row("miss", "미응답 · 연결 실패", "훈련주민 007", "SIM-0007", "연결 실패", "요청 없음", "10. 12. 03:20"),
    row("miss", "미응답 · 연결 실패", "훈련주민 010", "SIM-0009 · 공동", "미응답", "요청 없음", "10. 12. 03:20"),
    row("miss", "미응답 · 연결 실패", "훈련주민 012", "SIM-0012", "연결 실패", "요청 없음", "10. 12. 03:20"),
    row("ans", "공동 연락처 · 대상 확인", "훈련주민 009", "SIM-0009 · 공동", "전화 응답", "요청 없음", "10. 12. 03:20"),
    row("ans", "공동 연락처 · 대상 확인", "훈련주민 019", "SIM-0019 · 공동", "전화 응답", "요청 없음", "10. 12. 03:21")
  ];
  var TAGCLASS = { help: "tag--help", miss: "tag--miss", ans: "tag--share" };
  var TOTAL = { all: 40, help: 7, miss: 16, ans: 24, arr: 1, wait: 0 };

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function actions() {
    var w = el("div", "u__acts");
    w.appendChild(el("button", "mini", "조력자 배정")).type = "button";
    w.appendChild(el("button", "mini", "도착 확인")).type = "button";
    return w;
  }

  function renderUrgent() {
    var list = document.querySelector("[data-urgent]");
    if (!list) return;
    URGENT.forEach(function (u) {
      var li = el("li", "u");
      li.appendChild(el("span", "u__tag " + TAGCLASS[u.tag], u.label));
      var n = el("div", "u__name", u.name);
      n.appendChild(el("span", "u__meta", "훈련 가람마을 · " + u.meta));
      li.appendChild(n);
      li.appendChild(actions());
      list.appendChild(li);
    });
  }

  function renderRows(filter) {
    var body = document.querySelector("[data-rows]");
    var foot = document.querySelector("[data-rows-foot]");
    if (!body) return;
    body.textContent = "";
    var shown = ROWS.filter(function (r) { return filter === "all" || r.g === filter || (filter === "ans" && r.contact === "전화 응답"); });
    shown.forEach(function (r) {
      var tr = el("tr");
      var c1 = el("td"); c1.appendChild(el("span", "u__tag " + TAGCLASS[r.g], r.label)); tr.appendChild(c1);
      var c2 = el("td"); c2.appendChild(el("strong", null, r.name)); c2.appendChild(el("span", "td-sub", r.id + " · 훈련 가람마을")); tr.appendChild(c2);
      var c3 = el("td", null, r.contact + " · 1회"); c3.setAttribute("data-k", "연락"); tr.appendChild(c3);
      var c4 = el("td", null, "대피 미확인"); c4.setAttribute("data-k", "대피"); tr.appendChild(c4);
      var c5 = el("td", null, r.support); c5.setAttribute("data-k", "지원"); tr.appendChild(c5);
      var c6 = el("td", null, r.t); c6.setAttribute("data-k", "최근"); c6.appendChild(el("span", "td-sub", "6일 전")); tr.appendChild(c6);
      var c7 = el("td"); c7.appendChild(actions()); tr.appendChild(c7);
      body.appendChild(tr);
    });
    if (foot) foot.textContent = shown.length
      ? "목업 · " + TOTAL[filter] + "명 중 " + shown.length + "명 표시"
      : "목업 · 해당하는 주민 " + TOTAL[filter] + "명 — 이 미리보기에는 행을 넣지 않았습니다";
  }

  function countUp(root) {
    root.querySelectorAll("[data-count]").forEach(function (n) {
      var end = +n.getAttribute("data-count");
      if (reduce) { n.textContent = end; return; }
      var t0 = null, dur = 1100;
      n.textContent = "0";
      function step(t) {
        if (!t0) t0 = t;
        var p = Math.min((t - t0) / dur, 1);
        n.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      }
      setTimeout(function () { requestAnimationFrame(step); }, 250);
    });
  }

  var ORDER = ["dashboard", "map", "list", "ai", "settings"];
  var TITLES = { dashboard: "산불 대피 상황판", map: "지도", list: "주민 목록", ai: "AI 도우미", settings: "연결 설정" };
  var current = null, counted = false, pulseTimer = null;

  function moveBar(tab) {
    var bar = document.querySelector(".tabs__bar");
    if (!bar || !tab) return;
    bar.style.width = tab.offsetWidth + "px";
    bar.style.transform = "translateX(" + tab.offsetLeft + "px)";
  }

  function show(name) {
    if (ORDER.indexOf(name) < 0) name = "dashboard";
    if (name === current) return;
    var prev = current;
    current = name;
    document.querySelectorAll("[data-tab]").forEach(function (t) {
      var on = t.getAttribute("data-tab") === name;
      t.setAttribute("aria-selected", on ? "true" : "false");
      if (on) moveBar(t);
    });
    var title = document.querySelector("[data-title]");
    if (title) title.textContent = TITLES[name];
    document.querySelectorAll("[data-view]").forEach(function (v) {
      var on = v.getAttribute("data-view") === name;
      v.hidden = !on;
      v.classList.remove("is-in", "from-left", "is-shown");
      if (!on) return;
      if (prev && !reduce) {
        void v.offsetWidth;
        v.classList.add("is-in");
        if (ORDER.indexOf(name) < ORDER.indexOf(prev)) v.classList.add("from-left");
      }
      v.querySelectorAll(".rise").forEach(function (r, i) { r.style.setProperty("--d", (i * 0.08) + "s"); });
      requestAnimationFrame(function () { requestAnimationFrame(function () { v.classList.add("is-shown"); }); });
      if (name === "dashboard" && !counted) { counted = true; countUp(v); }
      if (name === "map") v.querySelectorAll("[data-w]").forEach(function (b) { b.style.setProperty("--w", (+b.getAttribute("data-w") / 100).toFixed(3)); });
    });
    startPulse(name === "dashboard");
  }

  // 상태가 바뀐 주민 행을 차례로 은은하게 강조
  function startPulse(on) {
    clearInterval(pulseTimer);
    if (!on || reduce) return;
    var rows = document.querySelectorAll(".urgent .u");
    var i = 0;
    function next() {
      rows.forEach(function (r) { r.classList.remove("is-changed"); });
      var r = rows[i % rows.length];
      void r.offsetWidth;
      r.classList.add("is-changed");
      i += 1;
    }
    setTimeout(next, 1800);
    pulseTimer = setInterval(next, 4200);
  }

  function init() {
    renderUrgent();
    renderRows("all");
    document.querySelectorAll("[data-filter]").forEach(function (b) {
      b.addEventListener("click", function () {
        document.querySelectorAll("[data-filter]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        renderRows(b.getAttribute("data-filter"));
      });
    });
    document.querySelectorAll("[aria-pressed]").forEach(function (b) {
      if (b.hasAttribute("data-filter")) return;
      var group = b.parentElement;
      b.addEventListener("click", function () {
        group.querySelectorAll("[aria-pressed]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      });
    });
    document.querySelectorAll("[data-tab],[data-goto]").forEach(function (a) {
      a.addEventListener("click", function (ev) {
        ev.preventDefault();
        var name = a.getAttribute("data-tab") || a.getAttribute("data-goto");
        if (history.replaceState) history.replaceState(null, "", "#" + name);
        show(name);
      });
    });
    window.addEventListener("hashchange", function () { show(location.hash.slice(1)); });
    window.addEventListener("resize", function () { moveBar(document.querySelector('[data-tab][aria-selected="true"]')); });
    show(location.hash.slice(1));
  }

  if (document.readyState !== "loading") init();
  else document.addEventListener("DOMContentLoaded", init);
})();
