// Opens the add-document dialog, switches between its Text, PDF, and Web page forms, confirms deletes,
// and shows busy states while documents are added or re-indexed.
document.addEventListener("DOMContentLoaded", () => {
    setUpUploadDialog();
    setUpSourceChoice();
    setUpSelectedFileName();
    setUpBusyButtons();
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
        dialog.querySelector("input[name=document-source]:checked")?.focus();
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

function setUpSourceChoice() {
    const choices = document.querySelectorAll("input[name=document-source]");
    const panels = document.querySelectorAll("[data-source-panel]");

    choices.forEach((choice) => {
        choice.addEventListener("change", () => {
            choices.forEach((other) => other.closest("label").classList.toggle("active", other.checked));
            panels.forEach((panel) => {
                panel.hidden = panel.dataset.sourcePanel !== choice.value;
            });
        });
    });
}

function setUpSelectedFileName() {
    const input = document.getElementById("id_pdf-file");
    const nameLine = document.getElementById("pdf-file-name");
    if (!(input instanceof HTMLInputElement) || !(nameLine instanceof HTMLParagraphElement)) {
        return;
    }
    input.addEventListener("change", () => {
        const file = input.files[0];
        nameLine.hidden = !file;
        nameLine.textContent = file ? `Selected: ${file.name} (${formatFileSize(file.size)})` : "";
    });
}

function formatFileSize(bytes) {
    if (bytes < 1024 * 1024) {
        return `${Math.max(1, Math.round(bytes / 1024))} KB`;
    }
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function setUpBusyButtons() {
    document.querySelectorAll("form[data-busy-label]").forEach((form) => {
        const button = form.querySelector("button[type=submit]");
        const label = button?.querySelector("span");
        if (!(button instanceof HTMLButtonElement) || !label) {
            return;
        }
        const idleText = label.textContent;

        form.addEventListener("submit", () => {
            button.disabled = true;
            label.textContent = form.dataset.busyLabel;
            form.setAttribute("aria-busy", "true");
        });
        // Restores the button when the browser shows this page again from its back/forward cache.
        window.addEventListener("pageshow", () => {
            button.disabled = false;
            label.textContent = idleText;
            form.removeAttribute("aria-busy");
        });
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
