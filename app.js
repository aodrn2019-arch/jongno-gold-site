// 종로금은방 금거래소 수원영통점 — 시안 A
(function () {
  var toggle = document.querySelector('.nav-toggle');
  var menu = document.getElementById('mobile-menu');

  if (toggle && menu) {
    toggle.addEventListener('click', function () {
      var open = toggle.getAttribute('aria-expanded') === 'true';
      toggle.setAttribute('aria-expanded', String(!open));
      toggle.setAttribute('aria-label', open ? '메뉴 열기' : '메뉴 닫기');
      menu.hidden = open;
      document.body.classList.toggle('menu-open', !open);
    });
    menu.addEventListener('click', function (e) {
      if (e.target.tagName === 'A') {
        toggle.setAttribute('aria-expanded', 'false');
        menu.hidden = true;
        document.body.classList.remove('menu-open');
      }
    });
  }

  // 상단 '품목' 드롭다운 (데스크톱). 클릭·키보드로도 열고 닫는다.
  var drops = document.querySelectorAll('.nav-drop');
  function closeDrops(except) {
    drops.forEach(function (d) {
      if (d === except) return;
      d.classList.remove('is-open');
      var b = d.querySelector('.nav-drop__btn');
      if (b) b.setAttribute('aria-expanded', 'false');
    });
  }
  drops.forEach(function (drop) {
    var btn = drop.querySelector('.nav-drop__btn');
    if (!btn) return;
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      var open = drop.classList.contains('is-open');
      closeDrops(drop);
      drop.classList.toggle('is-open', !open);
      btn.setAttribute('aria-expanded', String(!open));
    });
    drop.addEventListener('mouseenter', function () {
      btn.setAttribute('aria-expanded', 'true');
    });
    drop.addEventListener('mouseleave', function () {
      if (!drop.classList.contains('is-open')) btn.setAttribute('aria-expanded', 'false');
    });
    drop.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        drop.classList.remove('is-open');
        btn.setAttribute('aria-expanded', 'false');
        btn.focus();
      }
    });
  });
  document.addEventListener('click', function (e) {
    drops.forEach(function (drop) {
      if (drop.contains(e.target)) return;
      drop.classList.remove('is-open');
      var b = drop.querySelector('.nav-drop__btn');
      if (b) b.setAttribute('aria-expanded', 'false');
    });
  });

  var year = document.getElementById('year');
  if (year) year.textContent = String(new Date().getFullYear());
})();
