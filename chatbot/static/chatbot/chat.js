// Sends chat messages to the Django API and displays the conversation.
document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-input");
    const messages = document.getElementById("chat-messages");
    const status = document.getElementById("chat-status");
    const submit = document.getElementById("chat-submit");
    const conversationList = document.getElementById("chat-conversations");
    const conversationStatus = document.getElementById("chat-list-status");
    const newChat = document.getElementById("chat-new");
    const mapToggle = document.getElementById("chat-map-toggle");
    const mapPanel = document.getElementById("chat-map-panel");
    const chatPage = document.querySelector(".chat-page");

    if (
        !(form instanceof HTMLFormElement)
        || !(input instanceof HTMLTextAreaElement)
        || !(messages instanceof HTMLDivElement)
        || !(conversationList instanceof HTMLUListElement)
        || !(conversationStatus instanceof HTMLParagraphElement)
        || !(newChat instanceof HTMLButtonElement)
        || !(mapToggle instanceof HTMLButtonElement)
        || !(mapPanel instanceof HTMLElement)
        || !(chatPage instanceof HTMLElement)
        || !(submit instanceof HTMLButtonElement)
    ) {
        return;
    }

    let conversationId = null;
    let conversations = [];
    let viewVersion = 0;

    mapToggle.addEventListener("click", () => {
        const isEnabled = mapToggle.getAttribute("aria-pressed") !== "true";
        mapToggle.setAttribute("aria-pressed", String(isEnabled));
        mapPanel.hidden = !isEnabled;
        chatPage.classList.toggle("map-enabled", isEnabled);
        mapToggle.title = isEnabled ? "Disable map" : "Enable map";
        mapToggle.querySelector("span").textContent = isEnabled ? "Disable map" : "Enable map";
    });

    function startNewChat() {
        viewVersion += 1;
        conversationId = null;
        status.textContent = "";
        status.classList.remove("chat-status-error");
        showWelcomeMessage(messages);
        renderConversations(conversationList, conversations, conversationId);
    }

    async function removeConversation(id) {
        if (!Number.isInteger(id) || id < 1 || !window.confirm("Delete this chat? This cannot be undone.")) {
            return;
        }
        try {
            await deleteConversation(form, id);
        } catch (error) {
            conversationStatus.textContent = error instanceof Error
                ? error.message
                : "The chat could not be deleted.";
            return;
        }
        if (id === conversationId) {
            startNewChat();
        }
        conversations = await loadConversations(
            form,
            conversationList,
            conversationStatus,
            conversationId,
        );
    }

    newChat.addEventListener("click", () => {
        startNewChat();
        input.focus();
    });

    conversationList.addEventListener("click", async (event) => {
        if (!(event.target instanceof Element)) {
            return;
        }
        const deleteButton = event.target.closest("[data-delete-conversation-id]");
        if (deleteButton instanceof HTMLButtonElement) {
            await removeConversation(Number(deleteButton.dataset.deleteConversationId));
            return;
        }
        const button = event.target.closest("[data-conversation-id]");
        if (!(button instanceof HTMLButtonElement)) {
            return;
        }
        await selectConversation(
            form,
            Number(button.dataset.conversationId),
            messages,
            status,
            conversationStatus,
            conversationList,
            conversations,
            (id) => { conversationId = id; },
            () => conversationId,
            () => { viewVersion += 1; return viewVersion; },
            () => viewVersion,
            (items) => { conversations = items; },
        );
    });

    input.addEventListener("keydown", (event) => {
        if (!isSendShortcut(event)) {
            return;
        }
        event.preventDefault();
        if (!submit.disabled) {
            form.requestSubmit(submit);
        }
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message) {
            input.focus();
            return;
        }

        const requestVersion = viewVersion;
        const requestConversationId = conversationId;
        appendMessage("user", message, messages);
        const thinking = showThinkingIndicator(messages);
        input.value = "";
        submit.disabled = true;
        status.textContent = "";
        status.classList.remove("chat-status-error");

        try {
            const result = await sendMessage(form, message, requestConversationId);
            thinking.remove();
            if (requestVersion === viewVersion) {
                conversationId = result.conversation_id;
                appendMessage(
                    "assistant",
                    result.message.content,
                    messages,
                    result.message.sources,
                    result.message.warning,
                );
                status.textContent = "";
            }
            conversations = await loadConversations(
                form,
                conversationList,
                conversationStatus,
                conversationId,
            );
        } catch (error) {
            if (requestVersion === viewVersion) {
                status.textContent = error instanceof Error
                    ? error.message
                    : "The message could not be sent. Please try again.";
                status.classList.add("chat-status-error");
            }
        } finally {
            thinking.remove();
            submit.disabled = false;
            if (requestVersion === viewVersion) {
                input.focus();
            }
        }
    });

    showWelcomeMessage(messages);
    loadConversations(form, conversationList, conversationStatus, conversationId)
        .then((items) => { conversations = items; });
});

async function loadConversations(form, list, status, activeConversationId) {
    status.textContent = "Loading conversations...";
    try {
        const response = await fetch(form.dataset.conversationsUrl, {
            headers: { "Accept": "application/json" },
        });
        const result = await parseResponse(response);
        if (
            !response.ok
            || !result
            || typeof result !== "object"
            || !Array.isArray(result.conversations)
        ) {
            throw new Error((result && result.error) || "Conversations could not be loaded.");
        }
        renderConversations(list, result.conversations, activeConversationId);
        status.textContent = result.conversations.length ? "" : "No conversations yet.";
        return result.conversations;
    } catch (error) {
        status.textContent = error instanceof Error
            ? error.message
            : "Conversations could not be loaded.";
        return [];
    }
}

// Enter sends; Shift+Enter inserts a newline; IME composition is left alone.
function isSendShortcut(event) {
    return event.key === "Enter" && !event.shiftKey && !event.isComposing;
}

function renderConversations(list, conversations, activeConversationId) {
    list.replaceChildren();
    for (const conversation of conversations) {
        const item = document.createElement("li");
        item.className = "chat-conversation-item";
        const title = conversation.title || "New chat";
        const button = document.createElement("button");
        button.type = "button";
        button.className = "chat-conversation-link";
        button.dataset.conversationId = String(conversation.id);
        button.textContent = title;
        if (conversation.id === activeConversationId) {
            button.setAttribute("aria-current", "true");
        }
        item.append(button, createDeleteButton(conversation.id, title));
        list.append(item);
    }
}

function createDeleteButton(id, title) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-conversation-delete";
    button.dataset.deleteConversationId = String(id);
    button.title = "Delete chat";
    button.setAttribute("aria-label", `Delete chat: ${title}`);
    const icon = document.createElement("i");
    icon.className = "bi bi-trash";
    icon.setAttribute("aria-hidden", "true");
    button.append(icon);
    return button;
}

async function deleteConversation(form, id) {
    const response = await fetch(`${form.dataset.conversationsUrl}${id}/`, {
        method: "DELETE",
        headers: {
            "Accept": "application/json",
            "X-CSRFToken": getCsrfToken(form),
        },
    });
    const result = await parseResponse(response);
    if (!response.ok || !result || result.deleted !== true) {
        throw new Error((result && result.error) || "The chat could not be deleted.");
    }
}

function getCsrfToken(form) {
    const csrfInput = form.elements.namedItem("csrfmiddlewaretoken");
    if (!(csrfInput instanceof HTMLInputElement)) {
        throw new Error("The security token is missing. Refresh the page and try again.");
    }
    return csrfInput.value;
}

async function selectConversation(
    form,
    id,
    messages,
    status,
    conversationStatus,
    conversationList,
    conversations,
    setConversationId,
    getConversationId,
    nextViewVersion,
    getViewVersion,
    setConversations,
) {
    if (!Number.isInteger(id) || id < 1) {
        return;
    }
    const requestVersion = nextViewVersion();
    setConversationId(id);
    status.textContent = "Loading conversation...";
    status.classList.remove("chat-status-error");
    messages.replaceChildren();
    renderConversations(conversationList, conversations, id);
    try {
        const response = await fetch(`${form.dataset.conversationsUrl}${id}/`, {
            headers: { "Accept": "application/json" },
        });
        const result = await parseResponse(response);
        if (
            requestVersion !== getViewVersion()
            || !response.ok
            || !result
            || typeof result !== "object"
            || !Array.isArray(result.messages)
        ) {
            if (requestVersion !== getViewVersion()) {
                return;
            }
            throw new Error((result && result.error) || "Conversation could not be loaded.");
        }
        for (const message of result.messages) {
            if (
                (message.role !== "user" && message.role !== "assistant")
                || typeof message.content !== "string"
                || !hasValidSourceDetails(message)
            ) {
                throw new Error("The conversation returned an unexpected response.");
            }
            appendMessage(
                message.role,
                message.content,
                messages,
                message.sources,
                message.warning,
            );
        }
        status.textContent = "";
        const items = await loadConversations(
            form,
            conversationList,
            conversationStatus,
            getConversationId(),
        );
        setConversations(items);
    } catch (error) {
        if (requestVersion === getViewVersion()) {
            status.textContent = error instanceof Error
                ? error.message
                : "Conversation could not be loaded.";
            status.classList.add("chat-status-error");
        }
    }
}

function showWelcomeMessage(container) {
    container.replaceChildren();
    const welcome = document.createElement("article");
    welcome.className = "chat-message chat-message-assistant";
    const label = document.createElement("p");
    label.className = "chat-message-label";
    label.textContent = "Assistant";
    const content = document.createElement("p");
    content.className = "chat-message-content";
    content.textContent = "Hi, I'm an AI assistant for practical relocation guidance after natural disasters. If you like, share your general area (not your street address), how many people need support, broad age ranges, and any accessibility or housing needs. Share only what you're comfortable sharing, and please don't include names or exact addresses.";
    welcome.append(label, content);
    container.append(welcome);
}

async function sendMessage(form, message, conversationId) {
    const csrfToken = getCsrfToken(form);
    const payload = { message };
    if (conversationId !== null) {
        payload.conversation_id = conversationId;
    }

    const response = await fetch(form.dataset.apiUrl, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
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
        || !hasValidSourceDetails(result.message)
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

function hasValidSourceDetails(message) {
    return Array.isArray(message.sources)
        && message.sources.every(isValidSource)
        && (message.warning === null || typeof message.warning === "string");
}

function isValidSource(source) {
    return source !== null
        && typeof source === "object"
        && Number.isInteger(source.number)
        && typeof source.title === "string"
        && isSameSiteUrlOrNull(source.url);
}

function isSameSiteUrlOrNull(url) {
    if (url === null) {
        return true;
    }
    return typeof url === "string" && url.startsWith("/") && !url.startsWith("//");
}

function appendMessage(role, content, container, sources = [], warning = null) {
    const message = document.createElement("article");
    message.className = `chat-message chat-message-${role}`;
    const label = document.createElement("p");
    label.className = "chat-message-label";
    label.textContent = role === "user" ? "You" : "Assistant";
    const text = document.createElement("p");
    text.className = "chat-message-content";
    text.textContent = content;
    message.append(label, text);
    if (warning) {
        message.append(createWarning(warning));
    }
    if (sources.length) {
        message.append(createSourceList(sources));
    }
    container.append(message);
    container.scrollTop = container.scrollHeight;
}

// Adds an animated placeholder bubble while the assistant prepares a reply.
function showThinkingIndicator(container) {
    const bubble = document.createElement("article");
    bubble.className = "chat-message chat-message-assistant chat-thinking";
    const label = document.createElement("p");
    label.className = "chat-message-label";
    label.textContent = "Assistant";
    const sparkles = document.createElement("p");
    sparkles.className = "chat-thinking-sparkles";
    for (let index = 0; index < 3; index += 1) {
        const icon = document.createElement("i");
        icon.className = "bi bi-stars";
        icon.setAttribute("aria-hidden", "true");
        sparkles.append(icon);
    }
    const text = document.createElement("span");
    text.className = "chat-thinking-text";
    text.textContent = "Thinking";
    sparkles.append(text);
    bubble.append(label, sparkles);
    container.append(bubble);
    container.scrollTop = container.scrollHeight;
    return bubble;
}

function createWarning(warning) {
    const note = document.createElement("p");
    note.className = "chat-message-warning";
    const icon = document.createElement("i");
    icon.className = "bi bi-exclamation-circle";
    icon.setAttribute("aria-hidden", "true");
    note.append(icon, ` ${warning}`);
    return note;
}

function createSourceList(sources) {
    const section = document.createElement("div");
    section.className = "chat-sources";
    const heading = document.createElement("p");
    heading.className = "chat-sources-label";
    heading.textContent = "Sources";
    const list = document.createElement("ul");
    for (const source of sources) {
        const item = document.createElement("li");
        item.append(createSourceEntry(source));
        list.append(item);
    }
    section.append(heading, list);
    return section;
}

function createSourceEntry(source) {
    const text = `[${source.number}] ${source.title}`;
    if (source.url === null) {
        const entry = document.createElement("span");
        entry.textContent = text;
        return entry;
    }
    const link = document.createElement("a");
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = text;
    return link;
}
