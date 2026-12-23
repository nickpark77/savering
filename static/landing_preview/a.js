(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var LOOP = 12000;
  var END = 11200;
  var PTS = [[1290,280],[1340,350],[1230,330],[1180,250],[1260,420],[1150,400],[1100,470],[1200,500],[1050,420],[990,500],
             [1060,560],[940,580],[1120,640],[1220,690],[1160,760],[880,650],[820,610],[1000,680],[780,700],[900,740]];
  var HELP = {1: 'help', 4: 'none', 8: 'help', 11: 'none', 15: 'help'};

  var svg = document.getElementById('map');
  var layer = document.getElementById('houses');
  var fire = document.getElementById('fire');
  var glow = document.getElementById('fire-glow');
  var cOk = document.getElementById('c-ok');
  var cHelp = document.getElementById('c-help');
  var cDone = document.getElementById('c-done');
  var ticker = document.getElementById('ticker');
  var toggle = document.getElementById('toggle');
  if (!svg || !layer) return;

  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  var houses = PTS.map(function (p, i) { return { x: p[0], y: p[1], no: i + 1 }; });
  houses.sort(function (a, b) {
    return Math.hypot(1440 - a.x, a.y) - Math.hypot(1440 - b.x, b.y);
  });
  houses.forEach(function (h, k) {
    h.help = HELP[k] || null;
    h.call = 600 + k * 370;
    h.out = h.call + 1100;
    h.arrive = Math.min(END, h.out + (h.help ? 2600 + (k % 3) * 300 : 1300 + (k % 4) * 350));
    h.label = '가구 ' + (h.no < 10 ? '0' : '') + h.no;
    var g = el('g', { 'class': 'house', transform: 'translate(' + h.x + ' ' + h.y + ')' }, layer);
    h.r1 = el('circle', { 'class': 'ring', r: 0, opacity: 0 }, g);
    h.r2 = el('circle', { 'class': 'ring', r: 0, opacity: 0 }, g);
    el('path', { 'class': 'body', d: 'M-11 1 0-10 11 1V11H-11Z' }, g);
    var b = el('g', { 'class': 'badge', transform: 'translate(11 -11)' }, g);
    el('circle', { r: 7.5 }, b);
    el('path', { d: 'm-3.4 0.2 2.2 2.3 4.4-4.6' }, b);
    h.g = g;
    h.state = '';
  });

  var last = { ok: -1, help: -1, done: -1, text: '' };

  function render(t) {
    var ok = 0, help = 0, done = 0, evT = -1, evText = '대상 주민 20명 · 전화 준비 중';
    for (var i = 0; i < houses.length; i++) {
      var h = houses[i], s = '';
      if (t >= h.call && t < h.out) s = 'is-call';
      else if (t >= h.out) s = h.help ? 'is-help' : 'is-ok';
      if (t >= h.arrive) s += ' is-done';
      if (s !== h.state) { h.g.setAttribute('class', 'house ' + s); h.state = s; }

      if (t >= h.call && t < h.out) {
        var p1 = ((t - h.call) / 700) % 1, p2 = (p1 + 0.5) % 1;
        h.r1.setAttribute('r', (12 + p1 * 30).toFixed(1));
        h.r1.setAttribute('opacity', ((1 - p1) * 0.9).toFixed(2));
        h.r2.setAttribute('r', (12 + p2 * 30).toFixed(1));
        h.r2.setAttribute('opacity', ((1 - p2) * 0.9).toFixed(2));
      } else if (h.r1.getAttribute('opacity') !== '0') {
        h.r1.setAttribute('opacity', '0');
        h.r2.setAttribute('opacity', '0');
      }

      if (t >= h.out) { if (h.help) help++; else ok++; }
      if (t >= h.arrive) done++;
      if (t >= h.call && h.call > evT) { evT = h.call; evText = h.label + ' · 전화 연결 중'; }
      if (t >= h.out && h.out > evT) {
        evT = h.out;
        evText = h.label + (h.help === 'help' ? ' · 도움 요청 → 조력자 인계' : h.help === 'none' ? ' · 응답 없음 → 조력자 인계' : ' · 대피 시작 응답');
      }
      if (t >= h.arrive && h.arrive > evT) { evT = h.arrive; evText = h.label + ' · 안전한 곳 도착 확인'; }
    }
    if (t >= END) evText = '20명 모두 도착 확인 · 명단 종료';
    if (ok !== last.ok) { cOk.textContent = ok; last.ok = ok; }
    if (help !== last.help) { cHelp.textContent = help; last.help = help; }
    if (done !== last.done) { cDone.textContent = done; last.done = done; }
    if (evText !== last.text) { ticker.textContent = evText; last.text = evText; }

    var f = t / LOOP, e = f < 0.5 ? 2 * f * f : 1 - Math.pow(-2 * f + 2, 2) / 2;
    var q = 0.5 * f + 0.5 * e, fx = 70 - 270 * q, fy = -45 + 170 * q;
    fire.setAttribute('transform', 'translate(' + fx.toFixed(1) + ' ' + fy.toFixed(1) + ')');
    var fade = t < 500 ? t / 500 : t > LOOP - 600 ? (LOOP - t) / 600 : 1;
    fire.setAttribute('opacity', fade.toFixed(2));
    glow.setAttribute('opacity', (0.48 + 0.1 * Math.sin(t / 170) + 0.06 * Math.sin(t / 63)).toFixed(2));
  }

  var mq = window.matchMedia('(max-width: 860px)');
  function fitView() {
    if (mq.matches) {
      svg.setAttribute('viewBox', '600 190 790 640');
      svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    } else {
      svg.setAttribute('viewBox', '0 0 1440 900');
      svg.setAttribute('preserveAspectRatio', 'xMidYMid slice');
    }
  }
  fitView();
  if (mq.addEventListener) mq.addEventListener('change', fitView); else mq.addListener(fitView);

  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce) {
    render(9000);
    if (toggle) toggle.hidden = true;
    return;
  }

  var start = performance.now(), paused = false, pausedAt = 0;
  function frame(now) {
    if (!paused) render((now - start) % LOOP);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  if (toggle) {
    toggle.addEventListener('click', function () {
      var now = performance.now();
      if (paused) { start += now - pausedAt; paused = false; }
      else { pausedAt = now; paused = true; }
      toggle.setAttribute('aria-pressed', String(paused));
      toggle.textContent = paused ? '재생' : '일시정지';
    });
  }
})();
