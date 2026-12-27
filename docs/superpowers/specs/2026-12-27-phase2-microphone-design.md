# Phase 2: See your voice

Status: approved 2026-12-27.

**Why:** the user cannot hear whether they are on pitch, so the app must show it. A wrong verdict is worse than none, because they cannot notice it.

**Goal:** press Sing, the instrumental plays, and the singer's pitch is drawn on the chart with one plain verdict: On pitch, Too low – go higher, Too high – go lower.

**Rules**
- On pitch is within half a semitone. Any octave counts: the voice is moved to the melody's octave.
- No verdict in silence, between notes, in uncertain sections, or when the voice is not clearly louder than leaked music. After 2 seconds without a voice during notes: "Can't hear you clearly – sing closer or turn the music down."
- Only the instrumental plays while singing. The original vocals leaking into the mic would look like perfect singing.
- Laptop speakers are the main case: echo cancellation is on, and a quiet check learns how loud the leftover music is relative to what is playing. "I'm using headphones" turns echo cancellation off.
- A level bar and the heard note show that the mic works. Blocked, missing, busy and unplugged mics each get a plain message.
- Audio never leaves the browser and is never stored.

**Approaches:** pitch detection in the browser (chosen: no delay, private, no GPU contention) or CREPE on the backend (possibly more accurate, but slower to respond and competes for the GPU).

**Not included:** score, report, saved attempts, delay calibration (a fixed allowance is used).

**Proof:** detection is measured on vocadito, clean and with leaked music; the whole page is run in Chrome with a recorded file as the microphone.
