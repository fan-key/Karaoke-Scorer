# Lyrics

Status: approved 2026-12-27.

**Goal:** the current line shows large under the chart and the next line fainter below it, in time with the song.

**Approaches:** LRCLIB, a free library of timed lyrics (chosen: right words, timed, no account); speech recognition on the vocals (any song, but wrong words and more GPU time); pasted text (no timing).

**Rules**
- Looked up once per song when its page is first opened, then kept in the song's folder. Being offline is not remembered as "no lyrics".
- Only the cleaned-up title (or the user's correction) is sent. Length and timing are compared on this computer.
- Every search word must appear in the result's artist or title. The version whose lines best fit the starts of sung phrases wins, and is shifted to fit them. If no shift stands out, the closest length is used unshifted and the page says the timing is unchecked.
- The user can search again with a corrected artist and title, and shift the timing. Both are remembered.
- Untimed lyrics show as plain scrolling text. No lyrics says so. Nothing is made up.

**Not included:** word-by-word highlighting.
