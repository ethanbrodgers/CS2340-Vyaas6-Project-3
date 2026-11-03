// Sends chat messages to the Django API and displays the conversation.
document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-input");
    const messages = document.getElementById("chat-messages");
    const status = document.getElementById("chat-status");
    const submit = document.getElementById("chat-submit");

    if (!(form instanceof HTMLFormElement) || !(input instanceof HTMLTextAreaElement)) {
        return;
    }

    let conversationId = null;
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message) {
            input.focus();
            return;
        }

        appendMessage("user", message, messages);
        input.value = "";
        submit.disabled = true;
        status.textContent = "Sending...";
        status.classList.remove("chat-status-error");

        try {
            const result = await sendMessage(form, message, conversationId);
            conversationId = result.conversation_id;
            appendMessage("assistant", result.message.content, messages);
            status.textContent = "";
        } catch (error) {
            status.textContent = error instanceof Error
                ? error.message
                : "The message could not be sent. Please try again.";
            status.classList.add("chat-status-error");
        } finally {
            submit.disabled = false;
            input.focus();
        }
    });
});

async function sendMessage(form, message, conversationId) {
    const csrfInput = form.elements.namedItem("csrfmiddlewaretoken");
    if (!(csrfInput instanceof HTMLInputElement)) {
        throw new Error("The security token is missing. Refresh the page and try again.");
    }

    const payload = { message };
    if (conversationId !== null) {
        payload.conversation_id = conversationId;
    }

    const response = await fetch(form.dataset.apiUrl, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfInput.value,
        },
        body: JSON.stringify(payload),
    });
    const result = await parseResponse(response);
    if (!result || typeof result !== "object" || Array.isArray(result)) {
        throw new Error("The server returned an unexpected response. Please try again.");
    }
    if (!response.ok) {
        throw new Error(result.error || "The message could not be sent. Please try again.");
    }
    if (
        !Number.isInteger(result.conversation_id)
        || result.conversation_id < 1
        || !result.message
        || typeof result.message.content !== "string"
    ) {
        throw new Error("The assistant returned an unexpected response.");
    }
    return result;
}

async function parseResponse(response) {
    const text = await response.text();
    try {
        return JSON.parse(text);
    } catch {
        throw new Error("The server returned an unexpected response. Please try again.");
    }
}

function appendMessage(role, content, container) {
    const message = document.createElement("article");
    message.className = `chat-message chat-message-${role}`;
    const label = document.createElement("p");
    label.className = "chat-message-label";
    label.textContent = role === "user" ? "You" : "Assistant";
    const text = document.createElement("p");
    text.className = "chat-message-content";
    text.textContent = content;
    message.append(label, text);
    container.append(message);
    container.scrollTop = container.scrollHeight;
}
