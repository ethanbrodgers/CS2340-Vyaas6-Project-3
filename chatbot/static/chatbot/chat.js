// Sends chat messages to the Django API and displays the conversation, a map of its places, and its todo lists.
const MAX_LOCATION_CHECKS = 15;
const LOCATION_CHECK_INTERVAL_MS = 2000;
// Todo lists are saved after the reply arrives, so the page keeps checking for up to 90 seconds.
const MAX_TODO_CHECKS = 45;
const TODO_CHECK_INTERVAL_MS = 2000;
const LOCATION_STATUSES = ["pending", "located", "not_found", "failed"];
const UNPLACED_STATUSES = ["not_found", "failed"];
const CONTINENTAL_US_BOUNDS = [[24.4, -125.0], [49.4, -66.9]];
const MAP_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const MAP_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const BRAND_LOGO_URL = "https://cdn.jsdelivr.net/npm/simple-icons@16.36.0/icons/";
const EXTERNAL_MAPS = [
    {
        name: "Google Maps",
        logo: "googlemaps",
        color: "#4285F4",
        url: (location) => `https://www.google.com/maps/search/?api=1&query=${location.latitude},${location.longitude}`,
    },
    {
        name: "Apple Maps",
        logo: "apple",
        color: "#000000",
        url: (location) => `https://maps.apple.com/?ll=${location.latitude},${location.longitude}`
            + `&q=${encodeURIComponent(location.name)}`,
    },
    {
        name: "OpenStreetMap",
        logo: "openstreetmap",
        color: "#7EBC6F",
        url: (location) => `https://www.openstreetmap.org/?mlat=${location.latitude}&mlon=${location.longitude}`
            + `#map=16/${location.latitude}/${location.longitude}`,
    },
];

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
    const todoToggle = document.getElementById("chat-todo-toggle");
    const todoPanel = document.getElementById("chat-todo-panel");
    const chatSidebar = document.getElementById("chat-sidebar");
    const chatListToggle = document.getElementById("chat-list-toggle");
    const mapElements = {
        container: document.getElementById("chat-map"),
        loading: document.getElementById("chat-map-loading"),
        loadingText: document.getElementById("chat-map-loading-text"),
        status: document.getElementById("chat-map-status"),
        located: document.getElementById("chat-map-located"),
        unplaced: document.getElementById("chat-map-unplaced"),
        unplacedList: document.getElementById("chat-map-unplaced-list"),
    };

    if (
        !(form instanceof HTMLFormElement)
        || !(input instanceof HTMLTextAreaElement)
        || !(messages instanceof HTMLDivElement)
        || !(conversationList instanceof HTMLUListElement)
        || !(conversationStatus instanceof HTMLParagraphElement)
        || !(newChat instanceof HTMLButtonElement)
        || !(mapToggle instanceof HTMLButtonElement)
        || !(mapPanel instanceof HTMLElement)
        || !(chatSidebar instanceof HTMLElement)
        || !(chatListToggle instanceof HTMLButtonElement)
        || !(submit instanceof HTMLButtonElement)
        || !(mapElements.container instanceof HTMLDivElement)
        || !(mapElements.loading instanceof HTMLDivElement)
        || !(mapElements.loadingText instanceof HTMLSpanElement)
        || !(mapElements.status instanceof HTMLParagraphElement)
        || !(mapElements.located instanceof HTMLUListElement)
        || !(mapElements.unplaced instanceof HTMLDivElement)
        || !(mapElements.unplacedList instanceof HTMLUListElement)
    ) {
        return;
    }

    let conversationId = null;
    let conversations = [];
    let viewVersion = 0;
    let locationMap = null;
    // Incremented to cancel earlier location loads and their repeat checks.
    let locationRequest = 0;
    let renderedLocations = null;
    let shownConversationId = null;

    chatListToggle.addEventListener("click", () => {
        const isExpanded = chatListToggle.getAttribute("aria-expanded") !== "true";
        setChatListExpanded(isExpanded);
        if (isExpanded && isNarrowChatLayout()) {
            closeOpenSidePanels();
        }
    });

    // Absent for accounts that do not keep todo lists.
    const todoView = createTodoView(form, todoPanel, messages);
    const sidePanels = [{
        toggle: mapToggle,
        panel: mapPanel,
        onOpen: () => {
            showMap();
            refreshLocations(conversationId);
        },
        onClose: () => {
            locationRequest += 1;
            hideMapLoading();
        },
    }];
    if (todoView !== null && todoToggle instanceof HTMLButtonElement) {
        sidePanels.push({
            toggle: todoToggle,
            panel: todoPanel,
            onOpen: () => todoView.refreshLists(),
            onClose: () => {},
        });
    }
    for (const entry of sidePanels) {
        entry.toggle.addEventListener("click", () => toggleSidePanel(entry));
    }
    if (document.documentElement.classList.contains("chat-narrow")) {
        setChatListExpanded(false);
        document.documentElement.classList.add("chat-list-synced");
    }

    // Only one side panel is open at a time, so the conversation keeps enough room.
    function toggleSidePanel(entry) {
        const isOpening = !isSidePanelOpen(entry.panel);
        for (const other of sidePanels) {
            if (other !== entry && isSidePanelOpen(other.panel)) {
                setSidePanel(other, false);
            }
        }
        if (isOpening && isNarrowChatLayout()) {
            setChatListExpanded(false);
        }
        setSidePanel(entry, isOpening);
    }

    function setChatListExpanded(isExpanded) {
        chatListToggle.setAttribute("aria-expanded", String(isExpanded));
        chatSidebar.classList.toggle("is-collapsed", !isExpanded);
        chatSidebar.inert = !isExpanded;
    }

    function closeOpenSidePanels() {
        for (const entry of sidePanels) {
            if (isSidePanelOpen(entry.panel)) {
                setSidePanel(entry, false);
            }
        }
    }

    function setSidePanel(entry, isOpen) {
        entry.toggle.setAttribute("aria-pressed", String(isOpen));
        setSidePanelOpen(entry.panel, isOpen);
        (isOpen ? entry.onOpen : entry.onClose)();
    }

    function showMap() {
        if (locationMap === null) {
            locationMap = createLocationMap(mapElements.container);
        }
        if (locationMap === null) {
            return;
        }
        // A map created or resized while its panel was hidden measures its size as zero.
        window.requestAnimationFrame(() => {
            locationMap.map.invalidateSize();
            fitLocationMap(locationMap);
        });
    }

    function clearLocations() {
        locationRequest += 1;
        shownConversationId = null;
        hideMapLoading();
        showLocations([]);
        mapElements.status.textContent = "No locations in this chat yet.";
    }

    function refreshLocations(id) {
        if (!isSidePanelOpen(mapPanel)) {
            return;
        }
        if (!Number.isInteger(id) || id < 1) {
            clearLocations();
            return;
        }
        if (id !== shownConversationId) {
            // Another chat's places should not stay on screen while this chat's places load.
            showLocations([]);
            shownConversationId = id;
            showMapLoading("Loading places...");
        }
        locationRequest += 1;
        pollLocations(id, locationRequest, 0);
    }

    function showMapLoading(text) {
        mapElements.loadingText.textContent = text;
        mapElements.loading.hidden = false;
        mapElements.status.textContent = "";
    }

    function hideMapLoading() {
        mapElements.loading.hidden = true;
    }

    async function pollLocations(id, request, attempt) {
        let result;
        try {
            result = await fetchLocations(form, id);
        } catch (error) {
            if (request === locationRequest) {
                hideMapLoading();
                mapElements.status.textContent = error instanceof Error
                    ? error.message
                    : "Map locations could not be loaded.";
            }
            return;
        }
        if (request !== locationRequest) {
            return;
        }
        showLocations(result.locations);
        const keepChecking = result.pending && attempt < MAX_LOCATION_CHECKS;
        showLocationProgress(result, keepChecking);
        if (keepChecking) {
            window.setTimeout(() => {
                if (request === locationRequest) {
                    pollLocations(id, request, attempt + 1);
                }
            }, LOCATION_CHECK_INTERVAL_MS);
        }
    }

    function showLocationProgress(result, keepChecking) {
        const finding = result.locations.filter((location) => location.status === "pending").length;
        if (keepChecking && finding > 0) {
            showMapLoading(`Finding ${finding} ${finding === 1 ? "place" : "places"}...`);
            return;
        }
        hideMapLoading();
        mapElements.status.textContent = locationStatusText(result);
    }

    // Redrawing closes any open popup, so the map is only redrawn when a place changed.
    function showLocations(locations) {
        const key = JSON.stringify(locations);
        if (key !== renderedLocations) {
            renderedLocations = key;
            renderLocations(locationMap, mapElements, locations, selectPlace);
        }
    }

    function selectPlace(marker) {
        if (locationMap !== null) {
            focusPlace(locationMap, marker);
        }
    }

    function startNewChat() {
        viewVersion += 1;
        conversationId = null;
        clearLocations();
        todoView?.showChat(null);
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
        const selectedId = Number(button.dataset.conversationId);
        refreshLocations(selectedId);
        todoView?.showChat(selectedId);
        await selectConversation(
            form,
            selectedId,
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
        // Footnotes attach to rendered replies, so they load once the messages are shown.
        if (conversationId === selectedId) {
            todoView?.watch(selectedId);
        }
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
                    result.message.id,
                );
                status.textContent = "";
                refreshLocations(conversationId);
                todoView?.watch(conversationId);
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

// The panel stays in the layout while closed so it can slide open; inert keeps it out of tab order.
function setSidePanelOpen(panel, isOpen) {
    panel.classList.toggle("is-open", isOpen);
    panel.inert = !isOpen;
}

function isNarrowChatLayout() {
    return window.matchMedia("(max-width: 700px)").matches;
}

function isSidePanelOpen(panel) {
    return panel.classList.contains("is-open");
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
                message.id,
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

function appendMessage(role, content, container, sources = [], warning = null, id = null) {
    const message = document.createElement("article");
    message.className = `chat-message chat-message-${role}`;
    if (Number.isInteger(id)) {
        message.dataset.messageId = String(id);
    }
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

// Adds a placeholder bubble with a spinner while the assistant prepares a reply.
function showThinkingIndicator(container) {
    const bubble = document.createElement("article");
    bubble.className = "chat-message chat-message-assistant chat-thinking";
    const label = document.createElement("p");
    label.className = "chat-message-label";
    label.textContent = "Assistant";
    const progress = document.createElement("p");
    progress.className = "chat-thinking-status";
    progress.append(createSpinner(), "Writing a reply...");
    bubble.append(label, progress);
    container.append(bubble);
    container.scrollTop = container.scrollHeight;
    return bubble;
}

function createSpinner() {
    const spinner = document.createElement("span");
    spinner.className = "spinner-border spinner-border-sm";
    spinner.setAttribute("aria-hidden", "true");
    return spinner;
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

function createLocationMap(container) {
    if (typeof window.L === "undefined") {
        container.classList.add("chat-map-unavailable");
        container.textContent = "The map could not be loaded.";
        return null;
    }
    const map = window.L.map(container);
    window.L.tileLayer(MAP_TILE_URL, {
        maxZoom: 19,
        attribution: MAP_ATTRIBUTION,
        // OpenStreetMap refuses tile requests without a Referer, and the site's default
        // same-origin policy sends none to other sites. This sends only the site's origin.
        referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(map);
    const locationMap = {
        map,
        markers: window.L.layerGroup().addTo(map),
        bounds: window.L.latLngBounds(CONTINENTAL_US_BOUNDS),
    };
    fitLocationMap(locationMap);
    return locationMap;
}

// Pin icons stand above their point, so the top needs more room than the other edges.
function fitLocationMap(locationMap) {
    locationMap.map.fitBounds(locationMap.bounds, {
        paddingTopLeft: [24, 48],
        paddingBottomRight: [24, 16],
        maxZoom: 12,
    });
}

function focusPlace(locationMap, marker) {
    locationMap.map.setView(marker.getLatLng(), Math.max(locationMap.map.getZoom(), 12));
    marker.openPopup();
}

function renderLocations(locationMap, elements, locations, onSelect) {
    const located = locations.filter((location) => location.status === "located");
    const unplaced = locations.filter((location) => UNPLACED_STATUSES.includes(location.status));
    const markers = drawMarkers(locationMap, located);
    const markerFor = new Map(located.map((location, index) => [location, markers[index]]));
    elements.located.replaceChildren(...locations
        .filter((location) => location.status === "located" || location.status === "pending")
        .map((location) => (location.status === "pending"
            ? createPendingEntry(location)
            : createLocatedEntry(location, markerFor.get(location), onSelect))));
    elements.unplacedList.replaceChildren(...unplaced.map(createUnplacedEntry));
    elements.unplaced.hidden = unplaced.length === 0;
}

function drawMarkers(locationMap, located) {
    if (locationMap === null) {
        return located.map(() => null);
    }
    locationMap.markers.clearLayers();
    const markers = located.map((location) => window.L
        .marker([location.latitude, location.longitude], { title: location.name, alt: location.name })
        .bindPopup(createPopupContent(location))
        .addTo(locationMap.markers));
    locationMap.bounds = located.length
        ? window.L.latLngBounds(located.map((location) => [location.latitude, location.longitude]))
        : window.L.latLngBounds(CONTINENTAL_US_BOUNDS);
    fitLocationMap(locationMap);
    return markers;
}

function createLocatedEntry(location, marker, onSelect) {
    const item = document.createElement("li");
    item.className = "chat-map-entry";
    if (marker === null) {
        item.append(createPlaceDetails(location));
    } else {
        item.append(createPlaceButton(location, marker, onSelect));
    }
    item.append(createExternalLinks(location));
    return item;
}

function createPlaceButton(location, marker, onSelect) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-map-place";
    const icon = document.createElement("i");
    icon.className = "bi bi-geo-alt";
    icon.setAttribute("aria-hidden", "true");
    button.append(icon, createPlaceDetails(location));
    button.addEventListener("click", () => onSelect(marker));
    return button;
}

// The logo file is used as a mask so it can be filled with the brand's own color.
function createBrandLogo(service) {
    const logo = document.createElement("span");
    logo.className = "chat-map-external-logo";
    logo.setAttribute("aria-hidden", "true");
    logo.style.setProperty("--logo", `url("${BRAND_LOGO_URL}${service.logo}.svg")`);
    logo.style.setProperty("--brand", service.color);
    return logo;
}

function createPopupContent(location) {
    const content = document.createElement("div");
    content.append(createPlaceDetails(location), createExternalLinks(location));
    return content;
}

function createExternalLinks(location) {
    const links = document.createElement("div");
    links.className = "chat-map-external";
    for (const service of EXTERNAL_MAPS) {
        const link = document.createElement("a");
        link.className = "chat-map-external-link";
        link.href = service.url(location);
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.title = `Open in ${service.name}`;
        link.setAttribute("aria-label", `Open ${location.name} in ${service.name} (opens in a new tab)`);
        link.append(createBrandLogo(service));
        links.append(link);
    }
    return links;
}

function createPendingEntry(location) {
    const item = document.createElement("li");
    item.className = "chat-map-entry";
    const place = document.createElement("div");
    place.className = "chat-map-place chat-map-place-pending";
    const details = createPlaceDetails(location);
    details.append(createDetailLine("chat-map-place-note", "Finding location..."));
    place.append(createSpinner(), details);
    item.append(place);
    return item;
}

function createUnplacedEntry(location) {
    const item = document.createElement("li");
    item.className = "chat-map-unplaced-entry";
    item.textContent = location.name;
    return item;
}

// Built from text nodes only, since names and addresses come from model output and an outside service.
function createPlaceDetails(location) {
    const details = document.createElement("span");
    details.className = "chat-map-place-details";
    details.append(createDetailLine("chat-map-place-name", location.name));
    if (location.address) {
        details.append(createDetailLine("chat-map-place-address", location.address));
    }
    if (location.approximate) {
        details.append(createDetailLine("chat-map-place-note", "Approximate location"));
    }
    return details;
}

function createDetailLine(className, text) {
    const line = document.createElement("span");
    line.className = className;
    line.textContent = text;
    return line;
}

function locationStatusText(result) {
    if (result.pending) {
        return "Some places are still being looked up. Open this chat again later to see them.";
    }
    return result.locations.length ? "" : "No locations in this chat yet.";
}

async function fetchLocations(form, id) {
    const url = form.dataset.locationsUrlTemplate.replace("/0/locations/", `/${id}/locations/`);
    const response = await fetch(url, { headers: { "Accept": "application/json" } });
    const result = await parseResponse(response);
    if (!response.ok) {
        throw new Error((result && result.error) || "Map locations could not be loaded.");
    }
    if (!isValidLocationResult(result, id)) {
        throw new Error("The map returned an unexpected response.");
    }
    return result;
}

function isValidLocationResult(result, id) {
    return result !== null
        && typeof result === "object"
        && result.conversation_id === id
        && typeof result.pending === "boolean"
        && Array.isArray(result.locations)
        && result.locations.every(isValidLocation);
}

function isValidLocation(location) {
    return location !== null
        && typeof location === "object"
        && typeof location.name === "string"
        && LOCATION_STATUSES.includes(location.status)
        && typeof location.address === "string"
        && typeof location.approximate === "boolean"
        && hasValidCoordinates(location);
}

function hasValidCoordinates(location) {
    if (location.status !== "located") {
        return true;
    }
    return isCoordinate(location.latitude, 90) && isCoordinate(location.longitude, 180);
}

function isCoordinate(value, limit) {
    return typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= limit;
}

// Todo panel and footnotes

function createTodoView(form, panel, messages) {
    if (!(panel instanceof HTMLElement)) {
        return null;
    }
    const elements = {
        status: document.getElementById("todo-panel-status"),
        lists: document.getElementById("todo-panel-lists"),
    };
    // Each counter is incremented to cancel earlier loads, like the map's location requests.
    const state = { chatId: null, notesRequest: 0, listsRequest: 0, notesKey: null };

    elements.lists.addEventListener("change", (event) => {
        if (event.target instanceof HTMLInputElement && event.target.classList.contains("todo-toggle")) {
            TodoChecklist.saveToggle(event.target, getCsrfToken(form));
        }
    });
    elements.lists.addEventListener("click", (event) => {
        const button = event.target instanceof Element ? event.target.closest(".todo-panel-delete") : null;
        if (button instanceof HTMLButtonElement) {
            removeList(button);
        }
    });

    function showChat(id) {
        state.chatId = id;
        state.notesRequest += 1;
        state.notesKey = null;
        elements.lists.replaceChildren();
        if (!Number.isInteger(id)) {
            refreshLists();
            return;
        }
        if (isSidePanelOpen(panel)) {
            showTodoLoading(elements.status, "Loading todo lists...");
        }
    }

    function watch(id) {
        state.chatId = id;
        state.notesRequest += 1;
        pollNotes(id, state.notesRequest, 0);
    }

    async function pollNotes(id, request, attempt) {
        let result;
        try {
            result = await fetchTodoNotes(panel, id);
        } catch (error) {
            if (request === state.notesRequest) {
                elements.status.textContent = error.message;
            }
            return;
        }
        if (request !== state.notesRequest) {
            return;
        }
        showTodoNotes(messages, result.notes, panel.dataset.todoPageUrl);
        updateListsIfChanged(result.notes);
        if (result.pending && attempt < MAX_TODO_CHECKS) {
            window.setTimeout(() => {
                if (request === state.notesRequest) {
                    pollNotes(id, request, attempt + 1);
                }
            }, TODO_CHECK_INTERVAL_MS);
        }
    }

    function updateListsIfChanged(notes) {
        const key = JSON.stringify(notes);
        if (key !== state.notesKey) {
            state.notesKey = key;
            refreshLists();
        }
    }

    async function refreshLists() {
        const id = state.chatId;
        if (!isSidePanelOpen(panel)) {
            return;
        }
        if (!Number.isInteger(id)) {
            elements.lists.replaceChildren();
            elements.status.textContent = "No todo lists from this chat yet.";
            return;
        }
        state.listsRequest += 1;
        const request = state.listsRequest;
        if (elements.lists.childElementCount === 0) {
            showTodoLoading(elements.status, "Loading todo lists...");
        }
        let html;
        try {
            html = await fetchTodoLists(panel, id);
        } catch (error) {
            if (request === state.listsRequest) {
                elements.status.textContent = error.message;
            }
            return;
        }
        if (request === state.listsRequest && id === state.chatId) {
            // Rendered by Django's escaping templates from this site's own endpoint.
            elements.lists.innerHTML = html;
            elements.status.textContent = "";
        }
    }

    async function removeList(button) {
        if (!window.confirm(button.dataset.confirmMessage)) {
            return;
        }
        button.disabled = true;
        try {
            await deleteTodoList(form, button.dataset.url);
        } catch (error) {
            button.disabled = false;
            window.alert(error.message);
            return;
        }
        refreshLists();
        watch(state.chatId);
    }

    return { showChat, watch, refreshLists };
}

function showTodoLoading(status, text) {
    status.replaceChildren(createSpinner(), ` ${text}`);
}

async function fetchTodoLists(panel, id) {
    const response = await fetch(todoUrl(panel.dataset.listsUrlTemplate, id), {
        headers: { "Accept": "text/html" },
    });
    if (!response.ok) {
        throw new Error("Todo lists could not be loaded.");
    }
    return response.text();
}

async function fetchTodoNotes(panel, id) {
    const response = await fetch(todoUrl(panel.dataset.notesUrlTemplate, id), {
        headers: { "Accept": "application/json" },
    });
    const result = await parseResponse(response);
    if (!response.ok) {
        throw new Error((result && result.error) || "Todo updates could not be loaded.");
    }
    if (!isValidTodoNotesResult(result, id)) {
        throw new Error("Todo updates returned an unexpected response.");
    }
    return result;
}

async function deleteTodoList(form, url) {
    const response = await fetch(url, {
        method: "DELETE",
        headers: { "Accept": "application/json", "X-CSRFToken": getCsrfToken(form) },
    });
    const result = await parseResponse(response);
    if (!response.ok || !result || result.deleted !== true) {
        throw new Error((result && result.error) || "The todo list could not be deleted.");
    }
}

function todoUrl(template, id) {
    return template.replace("/conversations/0/", `/conversations/${id}/`);
}

function isValidTodoNotesResult(result, id) {
    return result !== null
        && typeof result === "object"
        && result.conversation_id === id
        && typeof result.pending === "boolean"
        && Array.isArray(result.notes)
        && result.notes.every(isValidTodoNote);
}

function isValidTodoNote(note) {
    return note !== null
        && typeof note === "object"
        && Number.isInteger(note.message_id)
        && Array.isArray(note.lines)
        && note.lines.every((line) => typeof line === "string");
}

function showTodoNotes(container, notes, todoPageUrl) {
    container.querySelectorAll(".chat-todo-note").forEach((note) => note.remove());
    for (const note of notes) {
        const message = container.querySelector(`[data-message-id="${note.message_id}"]`);
        if (message !== null) {
            message.append(createTodoNote(note.lines, todoPageUrl));
        }
    }
}

// Built from text nodes only, since list titles and task names come from model output.
function createTodoNote(lines, todoPageUrl) {
    const section = document.createElement("div");
    section.className = "chat-todo-note";
    const heading = document.createElement("p");
    heading.className = "chat-sources-label";
    heading.textContent = "Todos";
    const list = document.createElement("ul");
    for (const line of lines) {
        const item = document.createElement("li");
        item.textContent = line;
        list.append(item);
    }
    const link = document.createElement("a");
    link.href = todoPageUrl;
    link.textContent = "View todo lists";
    section.append(heading, list, link);
    return section;
}
