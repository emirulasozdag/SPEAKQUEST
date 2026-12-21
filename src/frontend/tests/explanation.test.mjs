import assert from "node:assert/strict";
import test from "node:test";

// explanationNote builds DOM nodes; a minimal stand-in is enough for what it sets
function fakeDocument() {
  return {
    createElement: (tag) => ({
      tag,
      className: "",
      lang: "",
      textContent: "",
      children: [],
      append(...nodes) {
        this.children.push(...nodes);
      },
    }),
  };
}

globalThis.document = fakeDocument();
const { explanationNote } = await import("../js/components/explanation.js");

test("a Turkish explanation is labelled Açıklama and marked as Turkish", () => {
  const note = explanationNote("Fiilin ikinci hali kullanılır.", "small d-block", "tr");
  assert.equal(note.lang, "tr");
  assert.equal(note.children[0].textContent, "Açıklama: ");
  assert.equal(note.children[1], "Fiilin ikinci hali kullanılır.");
});

test("an English explanation is labelled Explanation and marked as English", () => {
  const note = explanationNote("Use the past form.", "small d-block", "en");
  assert.equal(note.lang, "en");
  assert.equal(note.children[0].textContent, "Explanation: ");
});

test("an explanation without a language, or with an unknown one, stays Turkish like the old ones", () => {
  for (const language of [undefined, null, "de", ""]) {
    const note = explanationNote("x", "small d-block", language);
    assert.equal(note.lang, "tr", String(language));
    assert.equal(note.children[0].textContent, "Açıklama: ");
  }
});

test("the class names are kept", () => {
  assert.match(explanationNote("x", "d-block", "en").className, /^sq-explanation d-block$/);
});
