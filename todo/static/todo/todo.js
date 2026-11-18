// Saves task check marks, updates list progress, and confirms todo list deletes on the Todo page.
document.addEventListener("DOMContentLoaded", () => {
    setUpToggles();
    setUpDeleteConfirmation();
});

function setUpToggles() {
    document.querySelectorAll(".todo-toggle").forEach((checkbox) => {
        checkbox.addEventListener("change", () => saveToggle(checkbox));
    });
}

async function saveToggle(checkbox) {
    const row = checkbox.closest(".todo-item");
    checkbox.disabled = true;
    try {
        const response = await fetch(checkbox.dataset.url, {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken() },
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "The task could not be updated.");
        }
        checkbox.checked = data.complete;
        row.classList.toggle("todo-item-complete", data.complete);
    } catch (error) {
        checkbox.checked = !checkbox.checked;
        window.alert(error.message || "The task could not be updated.");
    } finally {
        checkbox.disabled = false;
        updateProgress(checkbox.closest(".todo-list"));
    }
}

function updateProgress(list) {
    const total = list.querySelectorAll(".todo-toggle").length;
    const done = list.querySelectorAll(".todo-toggle:checked").length;
    const percent = total ? Math.round((100 * done) / total) : 0;
    const bar = list.querySelector(".todo-progress-bar");
    list.querySelector(".todo-done-count").textContent = String(done);
    bar.style.width = `${percent}%`;
    bar.setAttribute("aria-valuenow", String(percent));
}

function csrfToken() {
    const input = document.querySelector("input[name=csrfmiddlewaretoken]");
    return input instanceof HTMLInputElement ? input.value : "";
}

function setUpDeleteConfirmation() {
    const dialog = document.getElementById("confirm-dialog");
    const message = document.getElementById("confirm-dialog-message");
    if (!(dialog instanceof HTMLDialogElement) || !(message instanceof HTMLParagraphElement)) {
        return;
    }
    let pendingForm = null;

    document.querySelectorAll(".todo-delete-form").forEach((form) => {
        form.addEventListener("submit", (event) => {
            event.preventDefault();
            pendingForm = form;
            message.textContent = form.dataset.confirmMessage;
            dialog.returnValue = "";
            dialog.showModal();
        });
    });
    dialog.addEventListener("close", () => {
        if (dialog.returnValue === "confirm" && pendingForm) {
            pendingForm.submit();
        }
        pendingForm = null;
    });
}
