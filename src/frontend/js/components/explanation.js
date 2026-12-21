// The explanation of a mistake. The rest of the interface is English, so the note is labelled and
// marked with its own language: screen readers switch their voice and the player knows why the
// language changes. Each explanation carries the language it was written in (#133), so old Turkish
// ones stay Turkish after the player chooses English.

export const EXPLANATION_LANGUAGES = {
  tr: { lang: "tr", label: "Açıklama: " },
  en: { lang: "en", label: "Explanation: " },
};

export function explanationNote(text, className = "small d-block", language = "tr") {
  const { lang, label: labelText } = EXPLANATION_LANGUAGES[language] ?? EXPLANATION_LANGUAGES.tr;
  const note = document.createElement("span");
  note.className = `sq-explanation ${className}`;
  note.lang = lang;
  const label = document.createElement("strong");
  label.textContent = labelText;
  note.append(label, text);
  return note;
}
