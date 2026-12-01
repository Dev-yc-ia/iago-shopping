const form = document.querySelector("#assessment-form");
const rows = document.querySelector("#test-rows");
const template = document.querySelector("#test-row-template");
const add = document.querySelector("#add-test-row");
const maxSteps = 60;

function updateLimit() {
  add.disabled = rows.children.length >= maxSteps;
}

add.addEventListener("click", () => {
  let index = 0;
  while (form.elements.namedItem(`linha_${index}_minuto`)) index++;
  if (index >= maxSteps) return;
  rows.insertAdjacentHTML("beforeend", template.innerHTML.replaceAll("INDEX", String(index)));
  rows.lastElementChild.querySelector("input").focus();
  updateLimit();
});

form.addEventListener("click", event => {
  const remove = event.target.closest("[data-remove-row]");
  if (remove) {
    remove.closest("[data-test-row]").remove();
    updateLimit();
    add.focus();
  }
  const suggest = event.target.closest("[data-suggest]");
  if (suggest) {
    const key = suggest.dataset.suggest;
    const field = form.elements.namedItem(key);
    field.value = suggest.dataset.value;
    form.elements.namedItem(key + "_origem").value = "laudo";
    field.focus();
  }
});

updateLimit();

