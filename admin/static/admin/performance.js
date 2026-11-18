// Draws the Performance page charts and refreshes the summary every 30 seconds.
const REFRESH_INTERVAL_MS = 30000;
const COLORS = {
    first: "#2a78d6",
    second: "#eb6834",
    target: "#52514e",
    grid: "#e1e0d9",
    axis: "#c3c2b7",
    text: "#52514e",
    surface: "#ffffff",
};
let activeCharts = [];

document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("performance-summary");
    if (!container) {
        return;
    }
    drawCharts();
    window.setInterval(() => refreshSummary(container), REFRESH_INTERVAL_MS);
});

async function refreshSummary(container) {
    if (document.hidden) {
        return;
    }
    const errorAlert = document.getElementById("performance-error");
    try {
        const response = await fetch(container.dataset.url, { headers: { Accept: "text/html" } });
        if (!response.ok) {
            throw new Error(`Performance refresh failed with status ${response.status}.`);
        }
        container.innerHTML = await response.text();
        drawCharts();
        document.getElementById("performance-updated").textContent = new Date().toLocaleTimeString();
        errorAlert.hidden = true;
    } catch (error) {
        console.error(error);
        errorAlert.hidden = false;
    }
}

function drawCharts() {
    activeCharts.forEach((chart) => chart.destroy());
    activeCharts = [];
    const dataElement = document.getElementById("performance-chart-data");
    if (!dataElement) {
        return;
    }
    if (typeof Chart === "undefined") {
        console.error("Chart.js did not load, so the charts cannot be drawn.");
        return;
    }
    const data = JSON.parse(dataElement.textContent);
    activeCharts.push(drawResponseTimeChart(data), drawAttemptsChart(data));
}

function drawResponseTimeChart(data) {
    const target = data.labels.map(() => data.target_seconds);
    return new Chart(document.getElementById("response-time-chart"), {
        type: "line",
        data: {
            labels: data.labels,
            datasets: [
                lineSeries("Average", data.average_seconds, COLORS.first),
                lineSeries("95th percentile", data.p95_seconds, COLORS.second),
                targetSeries(`Target (${data.target_seconds.toFixed(1)} s)`, target),
            ],
        },
        options: chartOptions("Seconds", (value) => `${value.toFixed(1)} s`),
    });
}

function drawAttemptsChart(data) {
    const options = chartOptions("Attempts", (value) => `${value}`);
    options.scales.x.stacked = true;
    options.scales.y.stacked = true;
    options.scales.y.ticks.precision = 0;
    return new Chart(document.getElementById("attempts-chart"), {
        type: "bar",
        data: {
            labels: data.labels,
            datasets: [
                barSeries("Answered", data.answered, COLORS.first, 0),
                barSeries("Failed", data.failed, COLORS.second, { topLeft: 4, topRight: 4 }),
            ],
        },
        options,
    });
}

function lineSeries(label, values, color) {
    return {
        label,
        data: values,
        borderColor: color,
        backgroundColor: color,
        borderWidth: 2,
        pointRadius: 4,
        pointHoverRadius: 6,
        pointBorderColor: COLORS.surface,
        pointBorderWidth: 2,
        spanGaps: false,
        tension: 0,
    };
}

function targetSeries(label, values) {
    return {
        label,
        data: values,
        borderColor: COLORS.target,
        backgroundColor: COLORS.target,
        borderWidth: 1.5,
        borderDash: [6, 4],
        pointStyle: "line",
        pointRadius: 0,
        pointHoverRadius: 0,
    };
}

function barSeries(label, values, color, borderRadius) {
    return {
        label,
        data: values,
        backgroundColor: color,
        borderColor: COLORS.surface,
        borderWidth: { top: 2 },
        borderSkipped: "bottom",
        borderRadius,
        maxBarThickness: 24,
    };
}

function chartOptions(axisTitle, formatValue) {
    return {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
            legend: { position: "bottom", labels: { color: COLORS.text, usePointStyle: true, boxHeight: 8 } },
            tooltip: { callbacks: { label: (item) => tooltipLabel(item, formatValue) } },
        },
        scales: {
            x: { grid: { display: false }, border: { color: COLORS.axis }, ticks: { color: COLORS.text } },
            y: {
                beginAtZero: true,
                title: { display: true, text: axisTitle, color: COLORS.text },
                grid: { color: COLORS.grid },
                border: { display: false },
                ticks: { color: COLORS.text },
            },
        },
    };
}

function tooltipLabel(item, formatValue) {
    if (item.raw === null) {
        return `${item.dataset.label}: no answers`;
    }
    return `${item.dataset.label}: ${formatValue(item.raw)}`;
}
