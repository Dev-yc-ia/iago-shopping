const form = document.querySelector("#intake-form");
const entry = document.querySelector("#intake-entry");
const start = document.querySelector("#intake-start");
const flow = document.querySelector("#intake-flow");
const review = document.querySelector("#intake-review");
const reviewTabs = [...review.querySelectorAll('[role="tab"]')];
const reviewAnswers = document.querySelector("#review-answers");
const confirmation = document.querySelector("#intake-confirmed");
const panels = [...form.querySelectorAll("[data-panel]")];
const steps = [...document.querySelectorAll("[data-step]")];
const notice = document.querySelector("#notice-accepted");
const status = document.querySelector("#intake-status");
const fields = [...form.querySelectorAll("[data-question]")].map(wrapper => ({
  wrapper,
  input: wrapper.querySelector("input, select, textarea"),
  label: wrapper.querySelector("label"),
  error: wrapper.querySelector(".field-error"),
  section: Number(wrapper.closest("[data-panel]").dataset.panel),
  condition: wrapper.dataset.condition ? JSON.parse(wrapper.dataset.condition) : null,
}));
const controls = [...form.querySelectorAll(".intake-actions button")];
const byName = new Map(fields.map(field => [field.input.name, field]));
let section = null;
let visited = 0;
let readyToReview = false;
let busy = false;
let sent = false;
let csrf = form.elements.csrf.value;
let key;

function syncConditionals() {
  for (const { wrapper, input, condition, error } of fields) {
    if (!condition) continue;
    const [controller, values] = condition;
    wrapper.hidden = !values.includes(byName.get(controller).input.value);
    input.disabled = wrapper.hidden;
    if (wrapper.hidden) {
      input.value = "";
      input.removeAttribute("aria-invalid");
      error.hidden = true;
    }
  }
}

function controlState() {
  controls.forEach(button => { button.disabled = busy; });
  steps.forEach((button, index) => {
    button.disabled = busy || sent || section === null || index > visited;
    if (index === section || (section === null && !sent && index === 0)) {
      button.setAttribute("aria-current", "step");
    } else {
      button.removeAttribute("aria-current");
    }
  });
  form.setAttribute("aria-busy", String(busy));
}

function show(index, focus = true) {
  section = index;
  entry.hidden = index !== null;
  flow.hidden = index === null;
  panels.forEach((panel, position) => { panel.hidden = index !== position; });
  review.hidden = index !== panels.length;
  status.hidden = true;
  controlState();
  if (focus) {
    const heading = index === null ? start : (panels[index] || review).querySelector("h2");
    heading.focus();
  }
}

function answers(index = null) {
  return Object.fromEntries(fields
    .filter(({ input, section: fieldStep }) => !input.disabled && input.value.trim() !== ""
      && (index === null || index === fieldStep))
    .map(({ input }) => [input.name, input.value]));
}

function setErrors(errors = {}) {
  for (const { input, error } of fields) {
    const message = errors[input.name];
    error.textContent = message || "";
    error.hidden = !message;
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }
  const noticeError = document.querySelector("#notice-error");
  noticeError.textContent = errors.aviso || "";
  noticeError.hidden = !errors.aviso;
  if (errors.aviso) notice.setAttribute("aria-invalid", "true");
  else notice.removeAttribute("aria-invalid");
}

function focusError(errors) {
  const field = fields.find(({ input }) => errors[input.name]);
  if (field) {
    show(field.section, false);
    const group = field.wrapper.closest("details");
    if (group) group.open = true;
    field.input.focus();
  } else if (errors.aviso) {
    notice.focus();
  }
}

function showMessage(message) {
  status.textContent = message;
  status.hidden = false;
  status.scrollIntoView({ block: "nearest" });
  status.focus({ preventScroll: true });
}

async function post(path, payload) {
  const request = () => fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify(payload),
  });
  let response = await request();
  if (response.status === 403) {
    const refresh = await fetch("/api/anamnese/csrf", { cache: "no-store" });
    if (refresh.ok) {
      csrf = (await refresh.json()).csrf;
      response = await request();
    }
  }
  const data = await response.json();
  if (!response.ok && !data.errors) {
    throw new Error(typeof data.detail === "string" ? data.detail : "");
  }
  return data;
}

async function perform(action) {
  if (busy) return;
  busy = true;
  status.hidden = true;
  controlState();
  try {
    await action();
  } catch (error) {
    showMessage(error.message && error.name === "Error" ? error.message
      : "Não foi possível conectar. Suas respostas continuam nesta página. Tente novamente.");
  } finally {
    busy = false;
    controlState();
  }
}

function selectReviewCategory(index) {
  reviewTabs.forEach((tab, position) => {
    const active = position === index;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    reviewAnswers.children[position].hidden = !active;
  });
}

function buildReview(warnings) {
  const warningBox = document.querySelector("#review-warnings");
  warningBox.textContent = warnings.join(" ");
  warningBox.hidden = warnings.length === 0;
  reviewAnswers.replaceChildren();
  const values = answers();
  for (const [index, panel] of panels.entries()) {
    const block = document.createElement("section");
    block.className = "review-group";
    block.id = reviewTabs[index].getAttribute("aria-controls");
    block.setAttribute("role", "tabpanel");
    block.setAttribute("aria-labelledby", reviewTabs[index].id);
    const header = document.createElement("header");
    const title = document.createElement("h3");
    title.textContent = panel.querySelector("h2").textContent;
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "secondary";
    edit.textContent = "Corrigir";
    edit.setAttribute("aria-label", "Corrigir " + title.textContent);
    edit.addEventListener("click", () => {
      if (!busy) show(index);
    });
    header.append(title, edit);
    block.append(header);
    const list = document.createElement("dl");
    for (const { input, label, section: fieldStep } of fields) {
      const value = values[input.name];
      if (fieldStep !== index || value === undefined) continue;
      const question = document.createElement("dt");
      question.textContent = label.firstChild.textContent.trim();
      const answer = document.createElement("dd");
      answer.textContent = input.type === "date" ? value.split("-").reverse().join("/") : value.trim();
      list.append(question, answer);
    }
    if (!list.children.length) {
      const empty = document.createElement("p");
      empty.textContent = "Nenhuma resposta informada.";
      block.append(empty);
    } else {
      const scroll = document.createElement("div");
      scroll.className = "review-response-list";
      scroll.tabIndex = 0;
      scroll.setAttribute("role", "region");
      scroll.setAttribute("aria-label", "Respostas de " + title.textContent);
      scroll.append(list);
      block.append(scroll);
    }
    reviewAnswers.append(block);
  }
}

async function openReview() {
  const result = await post("/api/anamnese/validar", { answers: answers() });
  setErrors(result.errors);
  if (Object.keys(result.errors).length) {
    focusError(result.errors);
    return;
  }
  buildReview(result.warnings);
  selectReviewCategory(readyToReview ? section : 0);
  readyToReview = true;
  show(panels.length);
}

start.hidden = false;
start.addEventListener("click", () => {
  key ??= crypto.randomUUID();
  show(0);
});
steps.forEach((button, index) => button.addEventListener("click", () => show(index)));
reviewTabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectReviewCategory(index));
  tab.addEventListener("keydown", event => {
    const last = reviewTabs.length - 1;
    const next = {
      ArrowLeft: index === 0 ? last : index - 1,
      ArrowRight: index === last ? 0 : index + 1,
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectReviewCategory(next);
    reviewTabs[next].focus();
  });
});
form.addEventListener("input", event => {
  if (event.target === notice && notice.checked) {
    notice.removeAttribute("aria-invalid");
    document.querySelector("#notice-error").hidden = true;
  }
  syncConditionals();
  const field = byName.get(event.target.name);
  if (field) {
    field.input.removeAttribute("aria-invalid");
    field.error.hidden = true;
    notice.checked = false;
  }
});
form.querySelectorAll("[data-back]").forEach(button => button.addEventListener("click", () => {
  show(section > 0 ? section - 1 : null);
}));
form.querySelectorAll("[data-next]").forEach(button => button.addEventListener("click", () => perform(async () => {
  if (section === panels.length - 1 || readyToReview) {
    await openReview();
    return;
  }
  const result = await post("/api/anamnese/validar", { section, answers: answers(section) });
  setErrors(result.errors);
  if (Object.keys(result.errors).length) {
    focusError(result.errors);
    return;
  }
  visited = Math.max(visited, section + 1);
  show(section + 1);
})));
form.addEventListener("submit", event => {
  event.preventDefault();
  if (section !== panels.length || sent) return;
  perform(async () => {
    if (!notice.checked) {
      const errors = { aviso: "Confirme a leitura do aviso para enviar." };
      setErrors(errors);
      focusError(errors);
      return;
    }
    const result = await post("/api/anamnese", {
      key,
      catalog_version: form.dataset.catalog,
      notice_version: form.dataset.notice,
      notice_accepted: true,
      answers: answers(),
    });
    if (result.errors) {
      setErrors(result.errors);
      focusError(result.errors);
      return;
    }
    if (result.status !== "recebida") throw new Error("Confirmação indisponível. Tente novamente.");
    sent = true;
    section = null;
    form.reset();
    document.querySelector("#review-answers").replaceChildren();
    document.querySelector("#review-warnings").replaceChildren();
    flow.hidden = true;
    confirmation.hidden = false;
    confirmation.querySelector("h2").focus();
  });
});

syncConditionals();
controlState();

