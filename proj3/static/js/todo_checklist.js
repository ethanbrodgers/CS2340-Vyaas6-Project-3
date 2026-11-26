// Saves a todo task's check mark and updates its list's progress, for the Todo page and the chat todo panel.
const TodoChecklist = {
    async saveToggle(checkbox, csrfToken) {
        const row = checkbox.closest(".todo-item");
        checkbox.disabled = true;
        try {
            const response = await fetch(checkbox.dataset.url, {
                method: "POST",
                headers: { "X-CSRFToken": csrfToken, "Accept": "application/json" },
            });
            const data = await response.json().catch(() => ({}));
            if (!response.ok || typeof data.complete !== "boolean") {
                throw new Error(data.error || "The task could not be updated.");
            }
            checkbox.checked = data.complete;
            row.classList.toggle("todo-item-complete", data.complete);
        } catch (error) {
            checkbox.checked = !checkbox.checked;
            window.alert(error.message || "The task could not be updated.");
        } finally {
            checkbox.disabled = false;
            TodoChecklist.updateProgress(checkbox.closest(".todo-list"));
        }
    },

    updateProgress(list) {
        const total = list.querySelectorAll(".todo-toggle").length;
        const done = list.querySelectorAll(".todo-toggle:checked").length;
        const percent = total ? Math.round((100 * done) / total) : 0;
        const bar = list.querySelector(".todo-progress-bar");
        list.querySelector(".todo-done-count").textContent = String(done);
        bar.style.width = `${percent}%`;
        bar.setAttribute("aria-valuenow", String(percent));
    },
};
