// The one look for "nothing here yet" (#122). Loading text uses <p class="sq-loading"> in the page
// itself and a whole empty page uses <section class="sq-sheet sq-empty-page">; both are styled in
// notebook.css. This is the small note inside a list or a section.

// A note like "No quests completed yet." Use tag "li" inside a list.
export function emptyNote(text, tag = "p") {
  const note = document.createElement(tag);
  note.className = "sq-empty";
  note.textContent = text;
  return note;
}
