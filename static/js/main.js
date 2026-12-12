// Общие сценарии интерфейса: мобильное меню и подтверждение действий
document.addEventListener('DOMContentLoaded', function () {
  // Кнопка «бургер» раскрывает главное меню на смартфоне
  document.querySelectorAll('[data-toggle]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var target = document.getElementById(btn.dataset.toggle);
      if (target) { target.classList.toggle('open'); }
    });
  });
  // Кнопки с атрибутом data-confirm спрашивают подтверждение
  document.querySelectorAll('[data-confirm]').forEach(function (el) {
    el.addEventListener('click', function (e) {
      if (!window.confirm(el.dataset.confirm)) { e.preventDefault(); }
    });
  });
});
