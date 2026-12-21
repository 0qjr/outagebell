const TIME_FORMATS = {
  full: { dateStyle: "medium", timeStyle: "short" },
  hour: { hour: "2-digit", minute: "2-digit" },
  day: { day: "numeric", month: "short" },
};

const CHART_WIDTH = 960;
const CHART_HEIGHT = 240;

function formatTime(date, format) {
  return new Intl.DateTimeFormat(document.documentElement.lang, TIME_FORMATS[format]).format(date);
}

function showLocalTimes() {
  for (const element of document.querySelectorAll("time[data-format]")) {
    element.textContent = formatTime(new Date(element.dateTime), element.dataset.format);
  }
}

function refreshPeriodically() {
  const seconds = Number(document.body.dataset.refreshSeconds);
  if (!seconds) {
    return;
  }
  setInterval(() => {
    if (!document.hidden) {
      location.replace(location.pathname);
    }
  }, seconds * 1000);
}

function findNearestPoint(points, x) {
  return points.reduce((nearest, point) =>
    Math.abs(point.x - x) < Math.abs(nearest.x - x) ? point : nearest,
  );
}

function enableChartReading(chart) {
  const points = JSON.parse(chart.dataset.points);
  const plot = chart.querySelector(".chart-plot");
  const cursor = chart.querySelector(".chart-cursor");
  const tooltip = chart.querySelector(".chart-tooltip");

  plot.addEventListener("pointermove", (event) => {
    const area = plot.getBoundingClientRect();
    const x = ((event.clientX - area.left) / area.width) * CHART_WIDTH;
    const point = findNearestPoint(points, x);
    cursor.setAttribute("d", `M${point.x} 0V${CHART_HEIGHT}`);
    tooltip.textContent = `${point.ms} ms, ${formatTime(new Date(point.time * 1000), "full")}`;
    tooltip.classList.toggle("chart-tooltip-left", x > CHART_WIDTH / 2);
    tooltip.hidden = false;
  });

  plot.addEventListener("pointerleave", () => {
    cursor.setAttribute("d", "");
    tooltip.hidden = true;
  });
}

showLocalTimes();
refreshPeriodically();
document.querySelectorAll(".chart").forEach(enableChartReading);
