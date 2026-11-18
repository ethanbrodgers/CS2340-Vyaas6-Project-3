// Refreshes the usage log every few seconds and filters its tables by account name.
const REFRESH_INTERVAL_MS = 5000;

document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("usage-log");
    const filterInput = document.getElementById("usage-log-filter");
    if (!container || !filterInput) {
        return;
    }
    filterInput.addEventListener("input", () => applyFilter(container, filterInput.value));
    window.setInterval(() => refreshLog(container, filterInput), REFRESH_INTERVAL_MS);
});

async function refreshLog(container, filterInput) {
    if (document.hidden) {
        return;
    }
    const errorAlert = document.getElementById("usage-log-error");
    try {
        const response = await fetch(container.dataset.url, { headers: { Accept: "text/html" } });
        if (!response.ok) {
            throw new Error(`Log refresh failed with status ${response.status}.`);
        }
        container.innerHTML = await response.text();
        applyFilter(container, filterInput.value);
        document.getElementById("usage-log-updated").textContent = new Date().toLocaleTimeString();
        errorAlert.hidden = true;
    } catch (error) {
        console.error(error);
        errorAlert.hidden = false;
    }
}

function applyFilter(container, text) {
    const term = text.trim().toLowerCase();
    container.querySelectorAll("[data-filter-table]").forEach((table) => {
        let visibleCount = 0;
        table.querySelectorAll("tbody tr[data-account]").forEach((row) => {
            row.hidden = !row.dataset.account.includes(term);
            visibleCount += row.hidden ? 0 : 1;
        });
        table.querySelector("[data-filter-empty]").hidden = visibleCount > 0;
    });
}
