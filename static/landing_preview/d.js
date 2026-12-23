(function () {
  'use strict';
  // 탭이 보이지 않을 때 파동 애니메이션을 멈춘다.
  document.addEventListener('visibilitychange', function () {
    document.body.classList.toggle('paused', document.hidden);
  });
})();
