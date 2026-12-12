/**
 * Thin adapter over the browser SpeechRecognition API.
 *
 * Kept separate from React so the dictation hook can be tested without a real
 * microphone, and so Firefox/Safari (no support) degrade to "button hidden".
 */

export interface SpeechResultAlternative {
  transcript: string;
}

export interface SpeechResult {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechResultAlternative;
}

export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: SpeechResult;
  };
}

export interface SpeechRecognitionErrorEventLike {
  error: string;
  message?: string;
}

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  onstart: (() => void) | null;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

interface SpeechWindow {
  SpeechRecognition?: SpeechRecognitionCtor;
  webkitSpeechRecognition?: SpeechRecognitionCtor;
}

function speechWindow(): SpeechWindow | null {
  if (typeof window === "undefined") return null;
  return window as unknown as SpeechWindow;
}

/** Returns the browser constructor, or null when dictation is unavailable. */
export function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const win = speechWindow();
  if (!win) return null;
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

export function isDictationSupported(): boolean {
  return getSpeechRecognitionCtor() !== null;
}

/**
 * Builds a recogniser tuned for dictating into a text box: interim results on
 * (so the candidate sees words as they speak) and a single alternative.
 */
export function createRecognizer(lang: string): SpeechRecognitionLike | null {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) return null;
  const recognition = new Ctor();
  recognition.lang = lang;
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  return recognition;
}

/** Maps a SpeechRecognition error code to a short, user-safe message. */
export function describeSpeechError(code: string): string {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone access was blocked. Allow it in your browser to dictate.";
    case "no-speech":
      return "No speech detected — tap the mic and try again.";
    case "audio-capture":
      return "No microphone found on this device.";
    case "network":
      return "Dictation needs a network connection in this browser.";
    case "aborted":
      return "";
    default:
      return "Dictation stopped unexpectedly. Try again.";
  }
}

/** Default dictation language: the browser locale, falling back to English. */
export function defaultDictationLang(): string {
  if (typeof navigator === "undefined") return "en-US";
  return navigator.language || "en-US";
}
