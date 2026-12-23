// Each interruption also invalidates responses still streaming from the server.
export class VoiceTurns {
  private turn = 0;
  interrupt() {
    this.turn++;
    window.speechSynthesis?.cancel();
    return this.turn;
  }
  reply(turn: number, text: string, hinglish: boolean) {
    if (turn !== this.turn || !window.speechSynthesis || !text.trim()) return;
    const message = new SpeechSynthesisUtterance(text);
    message.lang = hinglish ? "hi-IN" : "en-IN";
    window.speechSynthesis.speak(message);
  }
}
