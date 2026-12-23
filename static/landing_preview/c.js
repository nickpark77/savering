/* 세이브링 랜딩 시안 C — 숫자 카운트업·스크롤 등장 */
(function () {
  "use strict";
  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduce && "IntersectionObserver" in window) root.classList.add("js");

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  function countUp(el, to, dec, ms, linear) {
    var start = null;
    function step(t) {
      if (start === null) start = t;
      var p = Math.min(1, (t - start) / ms);
      var e = linear ? p : 1 - Math.pow(1 - p, 3);
      el.textContent = (to * e).toFixed(dec);
      if (p < 1) requestAnimationFrame(step);
      else el.textContent = to.toFixed(dec);
    }
    requestAnimationFrame(step);
  }

  ready(function () {
    if (!root.classList.contains("js")) return;

    // 히어로: 93.3% 카운트업 + 점 그래프
    var num = document.querySelector(".count");
    if (num) {
      var to = parseFloat(num.getAttribute("data-to"));
      var dec = parseInt(num.getAttribute("data-dec"), 10) || 0;
      num.textContent = (0).toFixed(dec);
      setTimeout(function () { countUp(num, to, dec, 1600); }, 200);
    }
    var dots = document.querySelectorAll(".d");
    Array.prototype.forEach.call(dots, function (d, i) {
      d.style.transitionDelay = (120 + i * 30) + "ms";
    });
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        Array.prototype.forEach.call(dots, function (d) { d.classList.add("on"); });
      });
    });

    var seqVal = document.getElementById("seqVal");
    var race = document.getElementById("race");
    var msgs = document.querySelectorAll(".msg");

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        var el = en.target;
        el.classList.add("in");
        io.unobserve(el);

        if (el.classList.contains("phone-wrap")) {
          Array.prototype.forEach.call(msgs, function (m, i) {
            setTimeout(function () { m.classList.add("on"); }, 250 + i * 420);
          });
        }
        if (el === race) {
          el.classList.add("run");
          if (seqVal) { seqVal.textContent = "0"; countUp(seqVal, 120, 0, 3200, true); }
        }
      });
    }, { threshold: 0.25, rootMargin: "0px 0px -8% 0px" });

    Array.prototype.forEach.call(document.querySelectorAll(".reveal"), function (el) { io.observe(el); });
  });
})();
