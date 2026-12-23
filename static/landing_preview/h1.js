(function () {
  'use strict';
  var root = document.documentElement;
  root.classList.add('js');
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var NS = 'http://www.w3.org/2000/svg';

  // 합성 주민 40명 상태 (현 상황판 값: 응답 24 = 대피 시작 13 + 그 밖 3 + 도움 요청 7 + 도착 1, 미응답 16)
  var HELP = [6, 11, 16, 21, 26, 31, 36];
  var NONE = [2, 5, 7, 10, 12, 15, 18, 20, 23, 25, 28, 30, 33, 35, 38, 40];
  var DONE = [9];
  var ETC = [14, 27, 39];
  var LABEL = { go: '대피 시작 응답', etc: '그 밖의 응답', help: '도움 요청', none: '미응답·연결 실패', done: '도착 확인' };
  function stateOf(n) {
    if (HELP.indexOf(n) > -1) return 'help';
    if (NONE.indexOf(n) > -1) return 'none';
    if (DONE.indexOf(n) > -1) return 'done';
    if (ETC.indexOf(n) > -1) return 'etc';
    return 'go';
  }
  function pad(n) { return (n < 10 ? '00' : '0') + n; }
  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  var box = document.getElementById('houses');
  var houses = [];
  for (var i = 1; i <= 40; i++) {
    var st = stateOf(i);
    var s = el('svg', { viewBox: '0 0 40 40', 'class': 'house ' + st, 'aria-hidden': 'true' });
    el('title', {}, s).textContent = '훈련주민 ' + pad(i) + ' · ' + LABEL[st];
    el('path', { 'class': 'walls', d: 'M10 17V33H30V17' }, s);
    el('path', { 'class': 'roof', d: 'M6 20 20 8 34 20' }, s);
    el('rect', { 'class': 'win', x: 16, y: 21, width: 8, height: 7, rx: 0.8 }, s);
    box.appendChild(s);
    houses.push(s);
  }

  // 긴급 확인 대상 카드
  var cards = document.getElementById('cards');
  [6, 11, 21, 26, 31, 36].forEach(function (n) {
    var c = document.createElement('article');
    c.className = 'card';
    c.innerHTML = '<span class="tag">도움 요청 · 배정 필요</span><h3>훈련주민 ' + pad(n) + '</h3>' +
      '<p class="meta">훈련 가람마을 · 보행 지원 · 6일 전</p>' +
      '<ol class="steps"><li class="ok"><i></i>전화 응답<br>1회</li><li><i></i>대피<br>미확인</li>' +
      '<li class="alert"><i></i>지원<br>도움 요청</li><li><i></i>조력자<br>배정</li><li><i></i>도착<br>확인</li></ol>';
    cards.appendChild(c);
  });

  // 숫자 카운트업
  function countUp() {
    var nums = document.querySelectorAll('[data-count]');
    if (reduce) return;
    var t0 = performance.now(), dur = 1400;
    nums.forEach(function (n) { n.textContent = '0'; });
    (function tick(now) {
      var p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      nums.forEach(function (n) { n.textContent = Math.round(+n.getAttribute('data-count') * e); });
      if (p < 1) requestAnimationFrame(tick);
    })(t0);
  }

  // 등장 순서: 머리 → 숫자 → 마을(집 → 창 불빛) → 요약 → 카드
  var reveals = Array.prototype.slice.call(document.querySelectorAll('.reveal'));
  if (reduce) {
    reveals.forEach(function (r) { r.classList.add('in'); });
    houses.forEach(function (h) { h.classList.add('show', 'on'); });
    Array.prototype.forEach.call(cards.children, function (c) { c.classList.add('in'); });
  } else {
    requestAnimationFrame(function () {
      reveals.forEach(function (r, k) { r.style.transitionDelay = (k * 0.12) + 's'; r.classList.add('in'); });
      setTimeout(countUp, 200);
      houses.forEach(function (h, k) {
        h.style.transitionDelay = (0.35 + k * 0.018) + 's';
        h.classList.add('show');
      });
      // 창 불빛: 무작위가 아닌 고정 순서로 하나씩 켠다(응답 → 도움 요청 → 도착)
      var order = houses.slice().sort(function (a, b) { return rank(a) - rank(b); });
      order.forEach(function (h, k) {
        setTimeout(function () { h.classList.add('on'); }, 1300 + k * 55 + (k % 3) * 40);
      });
      Array.prototype.forEach.call(cards.children, function (c, k) {
        c.style.transitionDelay = (0.9 + k * 0.07) + 's';
        c.classList.add('in');
      });
    });
  }
  function rank(h) {
    var c = h.getAttribute('class');
    var base = c.indexOf(' go') > -1 ? 0 : c.indexOf(' etc') > -1 ? 1 : c.indexOf(' none') > -1 ? 2 : c.indexOf(' help') > -1 ? 3 : 4;
    return base * 100 + houses.indexOf(h);
  }

  // 탭 전환
  var tabs = Array.prototype.slice.call(document.querySelectorAll('.tab'));
  var ink = document.querySelector('.tab-ink');
  var views = { dashboard: document.querySelector('[data-view="dashboard"]'), other: document.querySelector('[data-view="other"]') };
  var otherTitle = document.getElementById('other-title');
  function placeInk(t) {
    ink.style.width = t.offsetWidth + 'px';
    ink.style.transform = 'translateX(' + t.offsetLeft + 'px)';
  }
  function show(t) {
    tabs.forEach(function (x) { x.setAttribute('aria-selected', String(x === t)); });
    placeInk(t);
    var key = t.getAttribute('data-tab') === 'dashboard' ? 'dashboard' : 'other';
    var next = views[key], cur = views[key === 'dashboard' ? 'other' : 'dashboard'];
    if (key === 'other') otherTitle.textContent = t.textContent;
    if (reduce) { cur.hidden = true; next.hidden = false; return; }
    cur.classList.add('fading');
    setTimeout(function () {
      cur.hidden = true; cur.classList.remove('fading');
      next.classList.add('fading'); next.hidden = false;
      requestAnimationFrame(function () { requestAnimationFrame(function () { next.classList.remove('fading'); }); });
    }, 220);
  }
  tabs.forEach(function (t) { t.addEventListener('click', function () { show(t); }); });
  placeInk(tabs[0]);
  window.addEventListener('resize', function () {
    var a = document.querySelector('.tab[aria-selected="true"]'); if (a) placeInk(a);
  });

  // 범위 토글 · 목업 버튼
  document.querySelectorAll('.seg button').forEach(function (b, _, all) {
    b.addEventListener('click', function () { all.forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); }); });
  });
  var toast = document.getElementById('toast'), tt;
  document.querySelectorAll('[data-mock]').forEach(function (b) {
    b.addEventListener('click', function () {
      toast.hidden = false; clearTimeout(tt);
      tt = setTimeout(function () { toast.hidden = true; }, 2200);
    });
  });
})();
