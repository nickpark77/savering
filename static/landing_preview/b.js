(function () {
  "use strict";
  document.documentElement.classList.add("js");

  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var REPLIES = {
    go: "감사합니다. 도착하시면 현장 담당자가 확인합니다.",
    help: "등록하신 조력자께 바로 연락드리겠습니다."
  };

  function initCall() {
    var stage = document.querySelector("[data-call]");
    if (!stage) return;
    var timerEl = stage.querySelector("[data-timer]");
    var replyEl = stage.querySelector("[data-reply-text]");
    var keys = stage.querySelectorAll("[data-reply]");
    var timeouts = [];
    var tick = null;

    function clear() {
      timeouts.forEach(clearTimeout);
      timeouts = [];
      if (tick) { clearInterval(tick); tick = null; }
    }
    function at(ms, fn) { timeouts.push(setTimeout(fn, ms)); }
    function setTime(sec) {
      if (timerEl) timerEl.textContent = "통화 중 0:" + (sec < 10 ? "0" : "") + sec;
    }
    function startTimer() {
      var sec = 0;
      setTime(0);
      tick = setInterval(function () { sec = Math.min(sec + 1, 59); setTime(sec); }, 1000);
    }
    function resetReply() {
      stage.classList.remove("is-replied");
      replyEl.hidden = true;
      replyEl.textContent = "";
      keys.forEach(function (k) { k.removeAttribute("aria-pressed"); });
    }

    function play() {
      clear();
      resetReply();
      stage.classList.remove("is-1", "is-2", "is-3");
      if (reduce) {
        stage.classList.remove("is-ring");
        stage.classList.add("is-1", "is-2", "is-3");
        setTime(4);
        return;
      }
      stage.classList.add("is-ring");
      at(1700, function () {
        stage.classList.remove("is-ring");
        stage.classList.add("is-1");
        startTimer();
      });
      at(3000, function () { stage.classList.add("is-2"); });
      at(4200, function () { stage.classList.add("is-3"); });
    }

    keys.forEach(function (key) {
      key.addEventListener("click", function () {
        if (!stage.classList.contains("is-3")) return;
        var kind = key.getAttribute("data-reply");
        keys.forEach(function (k) { k.setAttribute("aria-pressed", k === key ? "true" : "false"); });
        stage.classList.add("is-replied");
        replyEl.textContent = REPLIES[kind] || "";
        replyEl.hidden = false;
      });
    });

    var replay = stage.querySelector("[data-replay]");
    if (replay) replay.addEventListener("click", play);

    play();
  }

  function initSteps() {
    var steps = document.querySelector("[data-steps]");
    if (!steps) return;
    if (reduce || !("IntersectionObserver" in window)) {
      steps.classList.add("is-in");
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) {
          steps.classList.add("is-in");
          io.disconnect();
        }
      });
    }, { threshold: 0.3 });
    io.observe(steps);
  }

  function initScroll() {
    var target = document.getElementById("how");
    document.querySelectorAll("[data-scroll]").forEach(function (a) {
      a.addEventListener("click", function (ev) {
        if (!target) return;
        ev.preventDefault();
        target.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
        target.focus({ preventScroll: true });
        if (history.replaceState) history.replaceState(null, "", "#how");
      });
    });
  }

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  ready(function () {
    initCall();
    initSteps();
    initScroll();
  });
})();
