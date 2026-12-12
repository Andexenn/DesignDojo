"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  createRecognizer,
  defaultDictationLang,
  describeSpeechError,
  isDictationSupported,
  type SpeechRecognitionLike,
} from "@/lib/speech";

interface UseDictationOptions {
  /** Receives the finished phrase; the caller appends it to the composer value. */
  onTranscript: (text: string) => void;
  lang?: string;
  /** Dictation is refused while the panel is answering. */
  disabled?: boolean;
}

export interface DictationState {
  supported: boolean;
  listening: boolean;
  /** Live words while the candidate is still speaking. */
  interim: string;
  error: string | null;
  toggle: () => void;
  stop: () => void;
  clearError: () => void;
}

/**
 * Browser dictation for the chat composer.
 *
 * Final phrases are handed to `onTranscript` one at a time (so the composer
 * stays a controlled input), while interim text is exposed for a live preview.
 */
export function useDictation({
  onTranscript,
  lang,
  disabled = false,
}: UseDictationOptions): DictationState {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const onTranscriptRef = useRef(onTranscript);
  const disabledRef = useRef(disabled);
  const langRef = useRef(lang ?? defaultDictationLang());

  // Feature detection must run after mount: the API is window-scoped and the
  // server render has no navigator.
  useEffect(() => {
    setSupported(isDictationSupported());
  }, []);

  useEffect(() => {
    onTranscriptRef.current = onTranscript;
  }, [onTranscript]);

  useEffect(() => {
    disabledRef.current = disabled;
    if (disabled) recognitionRef.current?.stop();
  }, [disabled]);

  const teardown = useCallback(() => {
    const recognition = recognitionRef.current;
    if (!recognition) return;
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.onend = null;
    recognition.onstart = null;
    try {
      recognition.abort();
    } catch {
      // Recognisers throw if already stopped; nothing to recover from.
    }
    recognitionRef.current = null;
    setListening(false);
    setInterim("");
  }, []);

  // Always release the microphone when the composer unmounts.
  useEffect(() => teardown, [teardown]);

  const stop = useCallback(() => {
    recognitionRef.current?.stop();
  }, []);

  const toggle = useCallback(() => {
    if (disabledRef.current) return;
    if (recognitionRef.current) {
      stop();
      return;
    }

    const recognition = createRecognizer(langRef.current);
    if (!recognition) {
      setSupported(false);
      return;
    }

    recognition.onstart = () => {
      setListening(true);
      setError(null);
    };

    recognition.onresult = (event) => {
      let finalText = "";
      let interimText = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const transcript = result[0]?.transcript ?? "";
        if (result.isFinal) finalText += transcript;
        else interimText += transcript;
      }
      setInterim(interimText.trim());
      const phrase = finalText.trim();
      if (phrase) onTranscriptRef.current(phrase);
    };

    recognition.onerror = (event) => {
      const message = describeSpeechError(event.error);
      if (message) setError(message);
      teardown();
    };

    recognition.onend = () => {
      setListening(false);
      setInterim("");
      recognitionRef.current = null;
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
      setListening(true);
      setError(null);
    } catch {
      setError("Could not start dictation. Try again.");
      teardown();
    }
  }, [stop, teardown]);

  return {
    supported,
    listening,
    interim,
    error,
    toggle,
    stop,
    clearError: () => setError(null),
  };
}
