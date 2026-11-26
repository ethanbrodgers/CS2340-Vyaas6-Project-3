// Saves task check marks, updates list progress, and confirms todo list deletes on the Todo page.
document.addEventListener("DOMContentLoaded", () => {
    setUpToggles();
    setUpDeleteConfirmation();
});

function setUpToggles() {
    document.querySelectorAll(".todo-toggle").forEach((checkbox) => {
        checkbox.addEventListener("change", () => TodoChecklist.saveToggle(checkbox, csrfToken()));
    });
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
