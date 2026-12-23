import test from "node:test";
import assert from "node:assert/strict";
import { VoiceTurns } from "./app/voice.ts";

test("interrupt stops playback, ignores late audio and permits the next reply", () => {
  let playing = null;
  globalThis.window = {
    speechSynthesis: {
      speak(message) {
        playing = message;
      },
      cancel() {
        playing = null;
      },
    },
  };
  globalThis.SpeechSynthesisUtterance = class {
    constructor(text) {
      this.text = text;
    }
  };
  const turns = new VoiceTurns();
  const first = turns.interrupt();
  turns.reply(first, "Order kar doon?", true);
  assert.equal(playing.lang, "hi-IN");
  turns.interrupt();
  assert.equal(playing, null);
  turns.reply(first, "Late audio", true);
  assert.equal(playing, null);
  turns.reply(turns.interrupt(), "New reply", false);
  assert.equal(playing.text, "New reply");
  assert.equal(playing.lang, "en-IN");
});
