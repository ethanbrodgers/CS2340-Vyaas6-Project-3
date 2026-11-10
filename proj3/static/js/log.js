// Refreshes the usage log every few seconds so new chats appear without reloading.
const REFRESH_INTERVAL_MS = 5000;

document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("usage-log");
    if (container) {
        window.setInterval(() => refreshLog(container), REFRESH_INTERVAL_MS);
    }
});

async function refreshLog(container) {
    try {
        const response = await fetch(container.dataset.url, { headers: { Accept: "text/html" } });
        if (!response.ok) {
            throw new Error(`Log refresh failed with status ${response.status}.`);
        }
        container.innerHTML = await response.text();
    } catch (error) {
        console.error(error);
    }
}
