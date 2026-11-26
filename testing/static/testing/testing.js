// Adds, edits, deletes, and runs the stored chatbot tests on the Testing page, showing each result in its row.
const testing = {
    page: null,
    tests: [],
    results: new Map(),
    selected: new Set(),
    expanded: new Set(),
    runningIds: new Set(),
    isRunning: false,
    editingId: null,
    // Increases each time the dialog opens, so a draft requested before that is ignored.
    formVersion: 0,
    isGenerating: false,
    // The last chatbot response put in the ideal answer box, to tell whether the user changed it.
    draftedAnswer: null,
    pendingDelete: null,
};

const RESULT_STYLES = {
    passed: { label: "Passed", icon: "bi-check-circle", className: "test-result-passed" },
    failed: { label: "Failed", icon: "bi-x-circle", className: "test-result-failed" },
    error: { label: "Error", icon: "bi-exclamation-circle", className: "test-result-failed" },
};

// Used in the form's "must not be empty" messages, matching the server's wording.
const FIELD_LABELS = { name: "Name", question: "Question", ideal_answer: "Ideal answer" };

// Matches the header columns in _test_table.html, so a details row spans the whole table.
const COLUMN_COUNT = 7;

document.addEventListener("DOMContentLoaded", () => {
    testing.page = document.getElementById("testing-page");
    if (!testing.page) {
        return;
    }
    setUpToolbar();
    setUpFormDialog();
    setUpDeleteDialog();
    loadTests();
});

function setUpToolbar() {
    document.getElementById("test-select-all").addEventListener("change", selectAll);
    document.getElementById("run-selected").addEventListener("click", () => runTests([...testing.selected]));
    document.getElementById("run-all").addEventListener("click", () => {
        runTests(testing.tests.map((test) => test.id));
    });
}

async function loadTests() {
    try {
        const data = await requestJson(testing.page.dataset.testsUrl);
        testing.tests = data.tests;
        forgetMissingTests();
        renderTests();
    } catch (error) {
        showPageError(error.message);
    } finally {
        document.getElementById("test-loading").hidden = true;
    }
}

function forgetMissingTests() {
    const ids = new Set(testing.tests.map((test) => test.id));
    for (const collection of [testing.results, testing.selected, testing.expanded]) {
        [...collection.keys()].filter((id) => !ids.has(id)).forEach((id) => collection.delete(id));
    }
}

// Table

function renderTests() {
    const rows = testing.tests.flatMap((test) => [buildTestRow(test), buildDetailsRow(test)]);
    document.getElementById("test-rows").replaceChildren(...rows);
    document.getElementById("test-table").hidden = testing.tests.length === 0;
    document.getElementById("test-empty").hidden = testing.tests.length > 0;
    updateToolbar();
}

function buildTestRow(test) {
    const row = document.createElement("tr");
    row.append(
        cellWith(selectBox(test)),
        textCell(test.name, "test-name-cell"),
        textCell(test.created_by, "d-none d-lg-table-cell"),
        textCell(test.question, "test-question-cell d-none d-md-table-cell"),
        textCell(scoreText(test.id), "test-score-cell text-right"),
        cellWith(resultLabel(test.id)),
        cellWith(rowActions(test)),
    );
    return row;
}

function selectBox(test) {
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = testing.selected.has(test.id);
    checkbox.setAttribute("aria-label", `Select ${test.name}`);
    checkbox.addEventListener("change", () => {
        toggleInSet(testing.selected, test.id, checkbox.checked);
        updateToolbar();
    });
    return checkbox;
}

function scoreText(testId) {
    const result = shownResult(testId);
    return result && result.score !== null ? asPercent(result.score) : "";
}

function resultLabel(testId) {
    if (testing.runningIds.has(testId)) {
        return runningLabel();
    }
    const result = shownResult(testId);
    if (!result) {
        return notRunLabel();
    }
    const style = RESULT_STYLES[result.error ? "error" : result.passed ? "passed" : "failed"];
    const label = document.createElement("span");
    label.className = `test-result ${style.className}`;
    label.append(icon(style.icon), ` ${style.label}`);
    return label;
}

function runningLabel() {
    const label = document.createElement("span");
    label.className = "test-result text-muted";
    label.append(spinner(), " Running");
    return label;
}

function rowActions(test) {
    const actions = document.createElement("div");
    actions.className = "test-actions test-row-actions";
    actions.append(
        detailsToggle(test),
        iconButton("bi-play-fill", `Run ${test.name}`, "btn-outline-primary", () => runTests([test.id]), testing.isRunning),
        iconButton("bi-pencil", `Edit ${test.name}`, "btn-outline-secondary", () => openForm(test), testing.isRunning),
        iconButton("bi-trash", `Delete ${test.name}`, "btn-outline-danger", () => confirmDelete(test), testing.isRunning),
    );
    return actions;
}

function detailsToggle(test) {
    const button = iconButton("bi-chevron-down", "", "btn-outline-secondary", () => {
        toggleInSet(testing.expanded, test.id, !testing.expanded.has(test.id));
        showDetailsState(button, test);
    }, !shownResult(test.id));
    button.setAttribute("aria-controls", detailsRowId(test.id));
    showDetailsState(button, test);
    return button;
}

function showDetailsState(button, test) {
    const isOpen = isDetailsOpen(test.id);
    button.querySelector("i").className = `bi ${isOpen ? "bi-chevron-up" : "bi-chevron-down"}`;
    button.setAttribute("aria-label", `${isOpen ? "Hide" : "Show"} answers for ${test.name}`);
    button.setAttribute("aria-expanded", String(isOpen));
    const detailsRow = document.getElementById(detailsRowId(test.id));
    if (detailsRow) {
        detailsRow.hidden = !isOpen;
    }
}

function isDetailsOpen(testId) {
    return testing.expanded.has(testId) && Boolean(shownResult(testId));
}

// A test being run shows a spinner, but its previous result is kept in case the run fails.
function shownResult(testId) {
    return testing.runningIds.has(testId) ? null : testing.results.get(testId);
}

function detailsRowId(testId) {
    return `test-details-${testId}`;
}

// Result details

function buildDetailsRow(test) {
    const row = document.createElement("tr");
    row.id = detailsRowId(test.id);
    row.className = "test-details-row";
    row.hidden = !isDetailsOpen(test.id);
    const cell = document.createElement("td");
    cell.colSpan = COLUMN_COUNT;
    const result = shownResult(test.id);
    if (result) {
        cell.append(...resultDetails(result));
    }
    row.append(cell);
    return row;
}

function resultDetails(result) {
    const parts = [];
    if (result.error) {
        parts.push(errorNote(result.error));
    }
    parts.push(answerComparison(result));
    if (result.answer) {
        parts.push(answerFacts(result));
    }
    return parts;
}

function errorNote(message) {
    const note = document.createElement("p");
    note.className = "test-result-failed mb-3";
    note.append(icon("bi-exclamation-circle"), ` ${message}`);
    return note;
}

function answerComparison(result) {
    const row = document.createElement("div");
    row.className = "row";
    row.append(
        answerCard("Chatbot answer", result.answer || "No answer."),
        answerCard("Ideal answer", result.ideal_answer),
    );
    return row;
}

function answerCard(heading, text) {
    const title = document.createElement("h3");
    title.className = "card-title small font-weight-bold mb-1";
    title.textContent = heading;
    const body = document.createElement("p");
    body.className = "card-text test-multiline text-break";
    body.textContent = text;
    const cardBody = document.createElement("div");
    cardBody.className = "card-body p-3";
    cardBody.append(title, body);
    const card = document.createElement("div");
    card.className = "card";
    card.append(cardBody);
    const column = document.createElement("div");
    column.className = "col-md-6 mb-3";
    column.append(card);
    return column;
}

function answerFacts(result) {
    const facts = document.createElement("dl");
    facts.className = "row small mb-0";
    addFact(facts, "Question type", result.question_type);
    addFact(facts, "Sources cited", result.sources.length > 0 ? result.sources.join("\n") : "None");
    return facts;
}

function addFact(list, term, text) {
    const termElement = document.createElement("dt");
    termElement.className = "col-sm-3 col-lg-2";
    termElement.textContent = term;
    const detail = document.createElement("dd");
    detail.className = "col-sm-9 col-lg-10 test-multiline text-break";
    detail.textContent = text;
    list.append(termElement, detail);
}

// Selecting and running

function selectAll(event) {
    testing.tests.forEach((test) => toggleInSet(testing.selected, test.id, event.target.checked));
    renderTests();
}

function updateToolbar() {
    const count = testing.selected.size;
    const selectAllBox = document.getElementById("test-select-all");
    selectAllBox.checked = count > 0 && count === testing.tests.length;
    selectAllBox.indeterminate = count > 0 && count < testing.tests.length;
    document.getElementById("run-selected-count").textContent = count > 0 ? ` (${count})` : "";
    document.getElementById("run-selected").disabled = testing.isRunning || count === 0;
    document.getElementById("run-all").disabled = testing.isRunning || testing.tests.length === 0;
    document.getElementById("test-add").disabled = testing.isRunning;
}

async function runTests(testIds) {
    startRun(testIds);
    try {
        const body = { test_ids: testIds };
        const data = await requestJson(testing.page.dataset.runUrl, { method: "POST", body });
        data.results.forEach((result) => testing.results.set(result.id, result));
        showSummary(data);
    } catch (error) {
        showPageError(error.message);
    } finally {
        finishRun();
    }
}

function startRun(ids) {
    showPageError("");
    testing.isRunning = true;
    testing.runningIds = new Set(ids);
    setStatus(`Running ${plural(ids.length, "test")}. This can take a minute.`);
    renderTests();
}

function finishRun() {
    testing.isRunning = false;
    testing.runningIds = new Set();
    setStatus("");
    renderTests();
}

function showSummary(data) {
    const summary = document.getElementById("run-summary");
    summary.textContent =
        `Last run: ${data.passed} passed, ${data.failed} failed, ${plural(data.errors, "error")}. ` +
        `A test passes at a similarity score of ${asPercent(data.threshold)} or higher.`;
    summary.hidden = false;
}

// Adding and editing: one step for the name and question, then one for the ideal answer

function setUpFormDialog() {
    const dialog = document.getElementById("test-dialog");
    document.getElementById("test-add").addEventListener("click", () => openForm(null));
    dialog.querySelectorAll("[data-dialog-close]").forEach((button) => {
        button.addEventListener("click", () => dialog.close());
    });
    dialog.querySelectorAll("[data-generate]").forEach((button) => {
        button.dataset.idleLabel = button.textContent.trim();
    });
    document.getElementById("test-next").addEventListener("click", goToAnswerStep);
    document.getElementById("test-back").addEventListener("click", () => showStep("question"));
    document.getElementById("test-regenerate").addEventListener("click", (event) => {
        generateDraft(event.currentTarget);
    });
    document.getElementById("test-form").addEventListener("submit", submitForm);
}

// A new test starts on the question step; an existing test opens on its saved ideal answer.
function openForm(test) {
    testing.editingId = test ? test.id : null;
    testing.formVersion += 1;
    setGenerating(null, false);
    document.getElementById("test-dialog-title").textContent = test ? "Edit test" : "Add a test";
    formField("name").value = test ? test.name : "";
    formField("question").value = test ? test.question : "";
    setIdealAnswer(test ? test.ideal_answer : "", null);
    document.getElementById("test-dialog").showModal();
    showStep(test ? "answer" : "question");
}

function showStep(step) {
    const isAnswerStep = step === "answer";
    document.getElementById("test-question-step").hidden = isAnswerStep;
    document.getElementById("test-answer-step").hidden = !isAnswerStep;
    // Next appears once there is an answer to go back to, so it is not lost by generating again.
    document.getElementById("test-next").hidden = !formField("ideal_answer").value.trim();
    showFormError("");
    formField(isAnswerStep ? "ideal_answer" : "name").focus();
}

function goToAnswerStep() {
    if (checkFilled(["name", "question"])) {
        showStep("answer");
    }
}

// Submitting from the question step generates a response; from the answer step it saves.
function submitForm(event) {
    event.preventDefault();
    if (document.getElementById("test-answer-step").hidden) {
        generateDraft(document.getElementById("test-generate"));
    } else {
        saveTest();
    }
}

async function generateDraft(button) {
    if (testing.isGenerating || !checkFilled(["name", "question"]) || !confirmReplaceAnswer()) {
        return;
    }
    // A response that arrives after the dialog was closed and reopened is ignored.
    const version = testing.formVersion;
    setGenerating(button, true);
    try {
        const answer = await requestDraft();
        if (version === testing.formVersion) {
            setIdealAnswer(answer, answer);
            showStep("answer");
        }
    } catch (error) {
        if (version === testing.formVersion) {
            showFormError(error.message);
        }
    } finally {
        if (version === testing.formVersion) {
            setGenerating(button, false);
        }
    }
}

async function requestDraft() {
    const body = { question: formField("question").value };
    const data = await requestJson(testing.page.dataset.draftUrl, { method: "POST", body });
    return data.answer;
}

// A saved or hand-edited answer is only replaced after the user agrees.
function confirmReplaceAnswer() {
    const answer = formField("ideal_answer").value;
    if (!answer.trim() || answer === testing.draftedAnswer) {
        return true;
    }
    return window.confirm("Replace the current ideal answer with a new response from the chatbot?");
}

function setIdealAnswer(text, draftedAnswer) {
    formField("ideal_answer").value = text;
    testing.draftedAnswer = draftedAnswer;
}

function setGenerating(activeButton, isGenerating) {
    testing.isGenerating = isGenerating;
    document.querySelectorAll("#test-form button").forEach((button) => {
        button.disabled = isGenerating;
    });
    document.querySelectorAll("#test-form [data-generate]").forEach((button) => {
        if (isGenerating && button === activeButton) {
            button.replaceChildren(spinner(), " Generating...");
        } else {
            button.textContent = button.dataset.idleLabel;
        }
    });
}

function checkFilled(fieldNames) {
    const missing = fieldNames.find((name) => !formField(name).value.trim());
    showFormError(missing ? `${FIELD_LABELS[missing]} must not be empty.` : "");
    if (missing) {
        formField(missing).focus();
    }
    return !missing;
}

async function saveTest() {
    if (!checkFilled(["ideal_answer"])) {
        return;
    }
    const saveButton = document.getElementById("test-save");
    saveButton.disabled = true;
    try {
        await submitTest(formPayload());
        document.getElementById("test-dialog").close();
        await loadTests();
    } catch (error) {
        showFormError(error.message);
    } finally {
        saveButton.disabled = false;
    }
}

function formPayload() {
    return {
        name: formField("name").value,
        question: formField("question").value,
        ideal_answer: formField("ideal_answer").value,
    };
}

function formField(name) {
    return document.getElementById("test-form").elements.namedItem(name);
}

async function submitTest(payload) {
    if (testing.editingId === null) {
        await requestJson(testing.page.dataset.testsUrl, { method: "POST", body: payload });
        return;
    }
    await requestJson(testUrl(testing.editingId), { method: "PUT", body: payload });
    // The old result no longer matches the edited question or ideal answer.
    testing.results.delete(testing.editingId);
    testing.expanded.delete(testing.editingId);
}

// Deleting

function setUpDeleteDialog() {
    const dialog = document.getElementById("confirm-dialog");
    dialog.addEventListener("close", async () => {
        const test = testing.pendingDelete;
        testing.pendingDelete = null;
        if (dialog.returnValue !== "confirm" || !test) {
            return;
        }
        try {
            await requestJson(testUrl(test.id), { method: "DELETE" });
            await loadTests();
        } catch (error) {
            showPageError(error.message);
        }
    });
}

function confirmDelete(test) {
    const dialog = document.getElementById("confirm-dialog");
    testing.pendingDelete = test;
    document.getElementById("confirm-dialog-message").textContent = `Delete the test "${test.name}"?`;
    dialog.returnValue = "";
    dialog.showModal();
}

function testUrl(testId) {
    // The page holds the URL for test 0; swap in the real ID.
    return testing.page.dataset.testUrl.replace(/\/0\/$/, `/${testId}/`);
}

// Shared helpers

async function requestJson(url, { method = "GET", body = null } = {}) {
    const headers = { Accept: "application/json", "X-CSRFToken": csrfToken() };
    if (body !== null) {
        headers["Content-Type"] = "application/json";
    }
    const response = await fetch(url, {
        method,
        headers,
        body: body === null ? null : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || `The request failed with status ${response.status}.`);
    }
    return data;
}

function csrfToken() {
    const input = document.querySelector("input[name=csrfmiddlewaretoken]");
    return input instanceof HTMLInputElement ? input.value : "";
}

function iconButton(iconClass, label, styleClass, onClick, disabled = false) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `btn btn-sm ${styleClass}`;
    button.disabled = disabled;
    button.setAttribute("aria-label", label);
    if (label) {
        button.title = label;
    }
    button.append(icon(iconClass));
    button.addEventListener("click", onClick);
    return button;
}

function spinner() {
    const element = document.createElement("span");
    element.className = "spinner-border spinner-border-sm";
    element.setAttribute("aria-hidden", "true");
    return element;
}

function icon(iconClass) {
    const element = document.createElement("i");
    element.className = `bi ${iconClass}`;
    element.setAttribute("aria-hidden", "true");
    return element;
}

function textCell(text, className = "") {
    const cell = document.createElement("td");
    cell.className = className;
    cell.textContent = text;
    return cell;
}

function cellWith(child) {
    const cell = document.createElement("td");
    cell.append(child);
    return cell;
}

function notRunLabel() {
    const label = document.createElement("span");
    label.className = "test-result text-muted";
    label.textContent = "Not run";
    return label;
}

function toggleInSet(set, value, include) {
    if (include) {
        set.add(value);
    } else {
        set.delete(value);
    }
}

// Scores are 0 to 1 similarities rounded to three places, so one decimal place shows them exactly.
function asPercent(score) {
    return `${Number((score * 100).toFixed(1))}%`;
}

function plural(count, noun) {
    return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function setStatus(message) {
    const status = document.getElementById("run-status");
    status.textContent = message;
    status.hidden = !message;
}

function showFormError(message) {
    const error = document.getElementById("test-form-error");
    error.textContent = message;
    error.hidden = !message;
}

function showPageError(message) {
    const error = document.getElementById("test-page-error");
    error.textContent = message;
    error.hidden = !message;
}
