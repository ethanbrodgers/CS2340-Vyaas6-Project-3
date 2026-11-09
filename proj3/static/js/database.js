// Opens the add-document dialog, confirms deletes, and shows busy states while documents are added or re-indexed.
document.addEventListener("DOMContentLoaded", () => {
    setUpUploadDialog();
    setUpUploadButton();
    setUpReindexButtons();
    setUpDeleteConfirmation();
});

function setUpUploadDialog() {
    const dialog = document.getElementById("document-upload-dialog");
    const openButton = document.getElementById("document-upload-open");
    if (!(dialog instanceof HTMLDialogElement) || !(openButton instanceof HTMLButtonElement)) {
        return;
    }
    const open = () => {
        dialog.showModal();
        dialog.querySelector("input:not([type=hidden]), textarea")?.focus();
    };

    openButton.addEventListener("click", open);
    dialog.querySelectorAll("[data-dialog-close]").forEach((button) => {
        button.addEventListener("click", () => dialog.close());
    });
    // A rejected upload comes back with errors, so show the form again instead of hiding them.
    if (dialog.hasAttribute("data-open-on-load")) {
        open();
    }
}

function setUpReindexButtons() {
    document.querySelectorAll(".document-reindex-form").forEach((form) => {
        const button = form.querySelector("button");
        const label = button.querySelector("span");
        form.addEventListener("submit", () => {
            button.disabled = true;
            label.textContent = "Re-indexing...";
        });
    });
}

function setUpUploadButton() {
    const uploadForm = document.getElementById("document-upload-form");
    const uploadButton = document.getElementById("document-upload-submit");
    if (!(uploadForm instanceof HTMLFormElement) || !(uploadButton instanceof HTMLButtonElement)) {
        return;
    }
    const label = uploadButton.querySelector("span");
    const idleText = label.textContent;

    uploadForm.addEventListener("submit", () => {
        uploadButton.disabled = true;
        label.textContent = "Adding...";
    });
    // Restores the button when the browser shows this page again from its back/forward cache.
    window.addEventListener("pageshow", () => {
        uploadButton.disabled = false;
        label.textContent = idleText;
    });
}

function setUpDeleteConfirmation() {
    const dialog = document.getElementById("confirm-dialog");
    const message = document.getElementById("confirm-dialog-message");
    if (!(dialog instanceof HTMLDialogElement) || !(message instanceof HTMLParagraphElement)) {
        return;
    }
    let pendingForm = null;

    document.querySelectorAll(".document-delete-form").forEach((form) => {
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
