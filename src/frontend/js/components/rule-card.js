// Rule cards (#121): a short rule and two examples for each skill, in a dialog over the page.
// Opened from a correction (dialogue), from "Practise next" (progress) and from a review card.
// The rules come from the API (app/content/rules.json); they are loaded once per page.

import { getRules } from "../api.js";
import { skillLabel } from "./skills.js";

let rulesRequest = null;

function loadRules() {
  // A failed request is not kept, so the next click tries again
  rulesRequest ??= getRules().then(
    (body) => new Map(body.rules.map((rule) => [rule.category, rule])),
    (error) => {
      rulesRequest = null;
      throw error;
    },
  );
  return rulesRequest;
}

let dialog = null;

function ruleDialog() {
  if (dialog) return dialog;
  dialog = document.createElement("dialog");
  dialog.className = "sq-rule-card";
  dialog.setAttribute("aria-labelledby", "rule-card-title");
  dialog.innerHTML = `
    <div class="d-flex justify-content-between align-items-start gap-3 mb-2">
      <div>
        <p class="small text-secondary mb-1" id="rule-card-skill"></p>
        <h2 class="sq-page-heading mb-0" id="rule-card-title"></h2>
      </div>
      <button type="button" class="btn-close" aria-label="Close the rule"></button>
    </div>
    <div id="rule-card-body"></div>`;
  dialog.querySelector(".btn-close").addEventListener("click", () => dialog.close());
  // A click on the dark area around the card closes it too
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  document.body.append(dialog);
  return dialog;
}

function exampleItem(example) {
  const item = document.createElement("li");
  item.className = "sq-fix-item";
  const wrong = document.createElement("span");
  wrong.className = "sq-wrong";
  wrong.textContent = example.wrong;
  const right = document.createElement("span");
  right.className = "sq-right";
  right.textContent = example.right;
  item.append(wrong, " → ", right);
  return item;
}

function ruleBody(rule) {
  const body = document.createDocumentFragment();
  const text = document.createElement("p");
  text.textContent = rule.rule;
  // The same rule in Turkish, marked so that screen readers switch their voice (as explanations do)
  const turkish = document.createElement("p");
  turkish.className = "sq-explanation small";
  turkish.lang = "tr";
  const label = document.createElement("strong");
  label.textContent = "Türkçesi: ";
  turkish.append(label, rule.rule_tr);
  const heading = document.createElement("p");
  heading.className = "small fw-bold mb-1";
  heading.textContent = "Examples";
  const list = document.createElement("ul");
  list.className = "list-unstyled mb-0";
  list.setAttribute("aria-label", "Examples");
  list.append(...rule.examples.map(exampleItem));
  body.append(text, turkish, heading, list);
  return body;
}

/** Opens the rule card of a skill. Focus goes back to `opener` (the button) when it closes. */
export async function openRuleCard(category, opener = null) {
  const box = ruleDialog();
  const body = box.querySelector("#rule-card-body");
  box.querySelector("#rule-card-skill").textContent = skillLabel(category);
  box.querySelector("#rule-card-title").textContent = "Loading the rule…";
  body.replaceChildren();
  box.onclose = () => opener?.focus();
  if (!box.open) box.showModal();
  try {
    const rule = (await loadRules()).get(category);
    if (!rule) throw new Error(`No rule card for ${category}`);
    box.querySelector("#rule-card-title").textContent = rule.title;
    body.replaceChildren(ruleBody(rule));
  } catch {
    box.querySelector("#rule-card-title").textContent = "The rule could not be loaded";
    const note = document.createElement("p");
    note.className = "mb-0";
    note.textContent = "Close this card and try again in a moment.";
    body.replaceChildren(note);
  }
}

/** A small button that opens the rule card of a skill. */
export function ruleButton(category, label = "See the rule") {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-link btn-sm p-0 sq-rule-link";
  button.textContent = label;
  // A page can have several of these: the name says which skill each one opens
  button.setAttribute("aria-label", `${label}: ${skillLabel(category)}`);
  button.setAttribute("aria-haspopup", "dialog");
  button.addEventListener("click", () => openRuleCard(category, button));
  return button;
}
