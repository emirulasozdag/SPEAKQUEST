// "Help" under each NPC line (#137): the line said more simply, or in Turkish. Asked only when the
// player clicks; the server keeps the answer, so the same line never needs the AI twice.

export const HELP_KINDS = [
  { kind: "simpler", label: "Say it more simply", heading: "More simply", lang: "en" },
  { kind: "turkish", label: "Türkçesi", heading: "Türkçesi", lang: "tr" },
];

export function helpProblemText(problem) {
  if (problem === "setup") {
    return "Help is not set up on this server right now. You can still answer, or ask the character to explain.";
  }
  return "Help is not available right now. Try again in a moment, or ask the character to explain.";
}

function helpLine(kind, text) {
  const { heading, lang } = HELP_KINDS.find((item) => item.kind === kind);
  const line = document.createElement("p");
  line.className = "sq-line-help-text";
  line.dataset.kind = kind;
  const label = document.createElement("span");
  label.className = "sq-line-help-label";
  label.textContent = `${heading}: `;
  const words = document.createElement("span");
  words.lang = lang;
  words.textContent = text;
  line.append(label, words);
  return line;
}

// messageId: the NPC line; stored: help given before ({ simpler, turkish }); speaker: the NPC's
// name; ask(messageId, kind) calls the API and returns { status, ai_problem, text }.
export function lineHelp(messageId, stored, speaker, ask) {
  const box = document.createElement("div");
  box.className = "sq-line-help";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "btn btn-link btn-sm p-0 sq-line-tool";
  toggle.textContent = "Help";
  toggle.setAttribute("aria-label", `Help with ${speaker}'s line`);
  toggle.setAttribute("aria-expanded", "false");

  const options = document.createElement("div");
  options.className = "sq-line-help-options";
  options.hidden = true;
  options.id = `line-help-${messageId}`;
  toggle.setAttribute("aria-controls", options.id);

  const results = document.createElement("div");
  results.className = "sq-line-help-results";
  results.setAttribute("aria-live", "polite");
  const note = document.createElement("p");
  note.className = "sq-line-help-note";
  note.hidden = true;

  const show = (kind, text, button) => {
    results.append(helpLine(kind, text));
    button.disabled = true;
  };

  for (const { kind, label } of HELP_KINDS) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline-secondary btn-sm";
    button.textContent = label;
    button.dataset.kind = kind;
    if (kind === "turkish") button.lang = "tr";
    if (stored?.[kind]) {
      show(kind, stored[kind], button);
    }
    button.addEventListener("click", async () => {
      note.hidden = true;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      try {
        const answer = await ask(messageId, kind);
        if (answer.status === "ok") {
          show(kind, answer.text, button);
          return;
        }
        note.textContent = helpProblemText(answer.ai_problem);
        note.hidden = false;
        button.disabled = false;
      } catch (error) {
        note.textContent = error?.message || helpProblemText("temporary");
        note.hidden = false;
        button.disabled = false;
      } finally {
        button.removeAttribute("aria-busy");
      }
    });
    options.append(button);
  }

  toggle.addEventListener("click", () => {
    const open = options.hidden;
    options.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
  });

  box.append(toggle, options, results, note);
  return box;
}
