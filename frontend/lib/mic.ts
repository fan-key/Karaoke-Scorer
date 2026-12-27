export function openMic(headphones: boolean): Promise<MediaStream> {
  if (!navigator.mediaDevices) throw new DOMException("", "NotSupportedError");
  return navigator.mediaDevices.getUserMedia({
    // Noise suppression and automatic gain are made for speech and damage singing.
    audio: { echoCancellation: !headphones, noiseSuppression: false, autoGainControl: false },
  });
}

export function micError(e: unknown): string {
  switch ((e as Error)?.name) {
    case "NotAllowedError":
      return "The microphone is blocked. Allow it for this page in your browser's address bar, then try again.";
    case "NotFoundError":
      return "No microphone was found. Plug one in and try again.";
    case "NotReadableError":
      return "The microphone is being used by another app. Close it and try again.";
    default:
      return "The microphone couldn't be started. Try again, or use a different browser.";
  }
}
