// One question before something that cannot be undone: a small window with two buttons.

/**
 * Resolves to true when the player presses `yes`; the other button and Escape change nothing. The
 * button that keeps things as they are comes first and is the prominent one.
 */
export function askFirst({ title, text, yes, no }) {
  const dialog = document.createElement("dialog");
  dialog.className = "sq-rule-card";
  dialog.setAttribute("aria-labelledby", "ask-first-title");
  dialog.setAttribute("aria-describedby", "ask-first-text");
  dialog.innerHTML = `
    <h2 class="sq-page-heading" id="ask-first-title"></h2>
    <p id="ask-first-text"></p>
    <form method="dialog" class="d-flex flex-wrap gap-2">
      <button class="btn btn-primary" value="no"></button>
      <button class="btn btn-outline-primary" value="yes"></button>
    </form>`;
  dialog.querySelector("h2").textContent = title;
  dialog.querySelector("p").textContent = text;
  dialog.querySelector("[value=no]").textContent = no;
  dialog.querySelector("[value=yes]").textContent = yes;
  document.body.append(dialog);
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "yes");
    });
  });
}
