// The Turkish explanation of a mistake. The rest of the interface is English, so it is labelled and
// marked as Turkish: screen readers switch their voice and the player knows why the language changes.

export function explanationNote(text, className = "small d-block") {
  const note = document.createElement("span");
  note.className = `sq-explanation ${className}`;
  note.lang = "tr";
  const label = document.createElement("strong");
  label.textContent = "Açıklama: ";
  note.append(label, text);
  return note;
}
