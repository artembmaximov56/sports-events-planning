// Диаграммы дашборда на Chart.js; данные приходят из шаблона в блоке chart-data
document.addEventListener('DOMContentLoaded', function () {
  var data = JSON.parse(JSON.parse(document.getElementById('chart-data').textContent));
  var palette = ['#1f4e8c', '#e8792b', '#2e8b57', '#8e44ad', '#c0392b', '#16a085'];
  Chart.defaults.font.family = '"Segoe UI", Roboto, Arial, sans-serif';
  Chart.defaults.maintainAspectRatio = false;

  // Мероприятия по месяцам: столбцы с накоплением
  new Chart(document.getElementById('ch-month'), {
    type: 'bar',
    data: { labels: data.month.labels, datasets: [
      { label: 'Проведено', data: data.month.done, backgroundColor: palette[2] },
      { label: 'Запланировано', data: data.month.plan, backgroundColor: palette[0] },
      { label: 'Отменено', data: data.month.cancel, backgroundColor: palette[4] }] },
    options: { scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } } }
  });

  // Участники по факультетам: горизонтальные столбцы
  new Chart(document.getElementById('ch-fac'), {
    type: 'bar',
    data: { labels: data.faculty.labels, datasets: [{ label: 'Принятых заявок', data: data.faculty.values, backgroundColor: palette[1] }] },
    options: { indexAxis: 'y', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } } }
  });

  // Загрузка залов по дням недели
  new Chart(document.getElementById('ch-load'), {
    type: 'bar',
    data: { labels: data.load.labels, datasets: data.load.series.map(function (s, i) {
      return { label: s.name, data: s.values, backgroundColor: palette[i % palette.length] }; }) },
    options: { scales: { y: { beginAtZero: true, title: { display: true, text: 'часов' } } } }
  });

  // Заявки по статусам: кольцевая диаграмма
  new Chart(document.getElementById('ch-apps'), {
    type: 'doughnut',
    data: { labels: data.apps.labels, datasets: [{ data: data.apps.values, backgroundColor: data.apps.colors }] },
    options: { plugins: { legend: { position: 'right' } } }
  });
});
