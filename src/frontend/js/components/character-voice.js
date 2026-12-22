// Plays the characters' AI voices: one <audio> element for the whole page.
//
// Browsers let a page make sound only after a click or a key press, and Safari remembers that for
// the element that was played then. A reply arrives seconds after "Send", so unlock() plays a moment
// of silence during the click, and the same element may then play the reply.

// 0.05 seconds of silence: 8000 samples a second, 8 bits, one channel
export function silentWav() {
  const samples = 400;
  const bytes = new Uint8Array(44 + samples).fill(128);
  const view = new DataView(bytes.buffer);
  const word = (at, text) => bytes.set([...text].map((letter) => letter.charCodeAt(0)), at);
  word(0, "RIFF");
  view.setUint32(4, 36 + samples, true);
  word(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 8000, true);
  view.setUint32(28, 8000, true);
  view.setUint16(32, 1, true);
  view.setUint16(34, 8, true);
  word(36, "data");
  view.setUint32(40, samples, true);
  return new Blob([bytes], { type: "audio/wav" });
}

export function createAudioPlayer(scope = globalThis) {
  let element = null;
  let address = null;
  let unlocked = false;
  // Counts what was asked last, so a late answer of an earlier sound changes nothing
  let turn = 0;

  function load(blob) {
    element ??= new scope.Audio();
    if (address) scope.URL.revokeObjectURL(address);
    address = scope.URL.createObjectURL(blob);
    element.onended = null;
    element.onerror = null;
    element.src = address;
  }

  return {
    unlock() {
      if (unlocked || !scope.Audio) return;
      const mine = (turn += 1);
      load(silentWav());
      element
        .play()
        .then(() => {
          unlocked = true;
        })
        .catch(() => {
          // Not during a click: the next one tries again
          if (mine === turn) unlocked = false;
        });
    },
    /** Resolves to true once the sound plays, to false when the browser cannot or may not play it. */
    async play(blob, rate, { onEnd }) {
      if (!scope.Audio) return false;
      const mine = (turn += 1);
      load(blob);
      // Slower or faster, but not lower or higher
      element.preservesPitch = true;
      element.defaultPlaybackRate = rate;
      element.playbackRate = rate;
      try {
        await element.play();
      } catch {
        return false;
      }
      if (mine !== turn) return false;
      unlocked = true;
      const over = () => {
        if (mine === turn) onEnd();
      };
      element.onended = over;
      // Broken halfway: the player can press Listen again
      element.onerror = over;
      if (element.ended) over();
      return true;
    },
    stop() {
      turn += 1;
      element?.pause();
    },
  };
}
