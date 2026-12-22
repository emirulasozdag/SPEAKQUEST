// The Voice section (#28, #138): reading aloud, listening mode and the voices, the same in a quest and
// in a free chat. The settings belong to the browser and count on both pages.

import { voiceLabel } from "./voice.js";

const PANEL = `
    <h2 id="voice-title" class="sq-page-heading">Voice</h2>
    <div class="form-check form-switch">
      <input class="form-check-input" type="checkbox" role="switch" id="voice-auto" aria-describedby="voice-auto-note">
      <label class="form-check-label" for="voice-auto">Read replies aloud</label>
    </div>
    <p id="voice-auto-note" class="small text-secondary mb-2">You hear and see every new reply.</p>
    <div class="form-check form-switch">
      <input class="form-check-input" type="checkbox" role="switch" id="voice-listening" aria-describedby="voice-listening-note">
      <label class="form-check-label" for="voice-listening">Listening mode</label>
    </div>
    <p id="voice-listening-note" class="small text-secondary mb-3">You only hear a new reply. Press <em>Show text</em> to read it too.</p>
    <p id="voice-none" class="small mb-3" hidden></p>
    <div class="form-check form-switch">
      <input class="form-check-input" type="checkbox" role="switch" id="voice-characters" aria-describedby="voice-characters-note">
      <label class="form-check-label" for="voice-characters">Character voices</label>
    </div>
    <p id="voice-characters-note" class="small text-secondary mb-3">Each character has their own AI voice. When it is not available, your browser's voice reads the line.</p>
    <label for="voice-select" class="form-label small mb-1">Browser voice</label>
    <select id="voice-select" class="form-select form-select-sm mb-3"></select>
    <label for="voice-rate" class="form-label small mb-1">Speed: <span id="voice-rate-value">1.0×</span></label>
    <input type="range" class="form-range mb-2" id="voice-rate" min="0.7" max="1.3" step="0.1">
    <button id="voice-test" type="button" class="btn btn-sm btn-outline-secondary">Test the browser voice</button>`;

/**
 * Fills and shows the section, unless the browser cannot read aloud. onListeningOff shows the text of
 * lines that were only heard; onChange runs when reading aloud or listening mode is switched.
 * Returns { refresh }, for a page that changed the settings itself.
 */
export function setupVoicePanel(panel, voice, { onListeningOff, onChange } = {}) {
  if (!voice.supported) return { refresh() {} };
  panel.innerHTML = PANEL;
  const auto = panel.querySelector("#voice-auto");
  const listening = panel.querySelector("#voice-listening");
  const characters = panel.querySelector("#voice-characters");
  const noVoice = panel.querySelector("#voice-none");
  const select = panel.querySelector("#voice-select");
  const rate = panel.querySelector("#voice-rate");
  const rateValue = panel.querySelector("#voice-rate-value");

  // The characters' own voices do not need the browser's
  function showNoVoice() {
    noVoice.hidden = voice.voices().length > 0;
    noVoice.textContent = voice.settings.characters
      ? "Your browser has no English voice. When a character's voice is not available, the text of the reply is shown at once."
      : "Your browser has no English voice, so the text of every reply stays visible.";
  }

  function fillVoices() {
    const voices = voice.voices();
    select.replaceChildren(
      ...voices.map((item) => {
        const option = document.createElement("option");
        option.value = item.voiceURI;
        option.textContent = voiceLabel(item);
        option.selected = item.voiceURI === voice.settings.voiceURI;
        return option;
      }),
    );
    select.disabled = voices.length === 0;
    showNoVoice();
    if (!voices.length) select.append(new Option("Your browser's default voice", ""));
  }

  function showSettings() {
    auto.checked = voice.settings.autoRead;
    listening.checked = voice.settings.listening;
    characters.checked = voice.settings.characters;
    rate.value = String(voice.settings.rate);
    rateValue.textContent = `${voice.settings.rate.toFixed(1)}×`;
  }

  showSettings();
  fillVoices();
  // Browsers load their voice list a little later
  window.speechSynthesis.addEventListener?.("voiceschanged", fillVoices);

  auto.addEventListener("change", () => {
    voice.update({ autoRead: auto.checked });
    if (!auto.checked) voice.stop();
    onChange?.();
  });
  listening.addEventListener("change", () => {
    voice.update({ listening: listening.checked });
    if (!listening.checked) onListeningOff();
    onChange?.();
  });
  characters.addEventListener("change", () => {
    voice.stop();
    voice.update({ characters: characters.checked });
    showNoVoice();
  });
  select.addEventListener("change", () => voice.update({ voiceURI: select.value || null }));
  rate.addEventListener("input", () => {
    const { rate: value } = voice.update({ rate: Number(rate.value) });
    rateValue.textContent = `${value.toFixed(1)}×`;
  });
  panel.querySelector("#voice-test").addEventListener("click", () => {
    voice.speak("Hello! This is how the characters will sound.");
  });
  panel.hidden = false;
  return { refresh: showSettings };
}
