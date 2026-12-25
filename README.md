# Hidden Prompter

A teleprompter window that **you can see but OBS can't**.

Start it by double-clicking **`Start Hidden Prompter.bat`**.

## How to use it for a recording

1. Copy your script (from Claude, a doc, anywhere) and paste it into the window (Ctrl+V or **Paste**).
   - Math and formatting are **tidied automatically**: `$\rho = \frac{m}{V} = 880\ \text{kg/m}^3$` becomes
     `ρ = m/V = 880 kg/m³`, `**bold**` shows as bold, and `##` / `**` symbols are hidden in read mode.
     If you typed or pasted something before this existed, click **Tidy** (Ctrl+Z undoes it).
   - Lines that start with `#`, or with "Problem 1", "Soal 2", "Nomor 3", "Question 4"…, become blue
     **section headings**, and you can jump between them.
2. Move and resize the window where you want it (or press **Ctrl+Alt+C** / click **Near camera** to put it at
   the top-center, right under the webcam, so you're looking toward the lens while you read; press it again to
   put the window back where it was). Then press **Ctrl+Alt+L**.
   - The window is now **click-through**: the mouse goes straight to whatever is behind it,
     so the cursor never changes over the script, and you can keep scrolling and clicking your other app.
   - **Scroll wheel still works**: turn the wheel with the pointer over the script and the script scrolls
     (the app behind doesn't). Move the pointer off the script and the wheel goes back to that app.
     Hold **Ctrl+Alt** while turning the wheel to scroll the script from anywhere on screen.
   - **Reading focus**: the line you're on is bright, the rest is dimmed, so you never lose your place
     when you glance at the PDF and back.
3. Start OBS and record. Move through the script with hotkeys that work from any app (table below).

## Scripts with a table (Tunjukkan | Ucapkan)

If your script is a table with one column for what to show and one for what to say, select it in Word (or
Google Docs, a web page, a chat) and paste it like any other script. Every row becomes:

```
[Excel, sheet Data. Klik A1]                  <- yellow cue: what to show, don't read it out loud
Ini data mentahnya. Satu baris berisi ...     <- white: what to say
```

- In read mode the cue and its speech light up together, and Ctrl+Alt+↓ / ↑ goes row by row. The next cue is
  already visible (dimmed) below, so you know where to go next.
- The columns are found by their titles: "Ucapkan", "Naskah", "Narasi", "Dialog", "Say", "Script"... is what you
  say, and all other columns go into the cue. A two-column table without titles works too: left = cue,
  right = speech.
- "Siapkan: ..." and "Catatan: ..." lines around the table also become cues.
- You can type cues yourself: put any line in [square brackets].

## Look at the document, not the script: follow mode

Press **Ctrl+Alt+T** (T for track) (or click **Follow**). The prompter shrinks to a narrow column, a bit taller
than it is wide (about 4–5 words per line), that rides **right beside your mouse pointer**, with the line you're
reading level with the pointer.

- Point at the part of the scanned page you're explaining, and the next words of your script sit right there.
  Your eyes stay on the document the whole time, so in the video it looks like you're reading your own work.
- The column sits to the right of the pointer (to the left near the right edge of the screen), so it doesn't
  cover the lines you're about to explain.
- The pointer never lands on the column, so you can still scroll and click the PDF normally, and the
  pointer in the recording just looks like you pointing at the page.
- Small wiggles (circling an equation while you talk) don't move the column. It only glides along when you move
  to another part of the page.
- Ctrl+Alt+↓ moves through a long paragraph one line at a time inside the column, then on to the next one.
  Hold Ctrl+Alt and turn the wheel to scroll it smoothly.
- Press Ctrl+Alt+T again to get the normal window back where it was. Ctrl+Alt+L (edit mode) also ends follow mode.

How to make it look natural:
- Glance at the column, take in a phrase, then **look at the page and say it**. Short glances look like you're
  checking your work; long stares look like reading.
- Short lines mean your eyes barely move sideways while you read. Ctrl+Alt+= / − change the text size.
- Make the column more see-through with Ctrl+Alt+[ so you can still see the handwriting underneath it.
- Want it wider or taller? Change `FOLLOW_WIDTH` (share of the screen width) or `FOLLOW_TALL` (height ÷ width)
  near the top of `hidden_prompter.pyw`.

## Hotkeys

| Keys | What it does |
|---|---|
| Ctrl+Alt+L | Lock (read mode, click-through) / unlock (edit mode) |
| Ctrl+Alt+↓ / ↑ | Next / previous line to read |
| Ctrl+Alt+N / B | Next / previous problem (section heading) |
| Ctrl+Alt+F | Reading focus on / off (when off, ↓ / ↑ just scroll) |
| Ctrl+Alt+T | Follow mode on / off: a small column that rides right beside the mouse pointer (Ctrl+Alt+M also works if no other app uses it) |
| Ctrl+Alt+C | Snap under the webcam / restore where it was before (same as the **Near camera** / **Restore** button) |
| Ctrl+Alt+PgDn / PgUp | Scroll a page |
| Ctrl+Alt+Home | Back to the top |
| Ctrl+Alt+P | Start / pause auto-scroll |
| Ctrl+Alt+→ / ← | Auto-scroll faster / slower |
| Ctrl+Alt+= / − | Bigger / smaller text |
| Ctrl+Alt+] / [ | Less / more see-through |
| Ctrl+Alt+H | Hide / show the window |
| Ctrl+Alt+Q | Quit |

Your script and settings are saved automatically to `%APPDATA%\HiddenPrompter\`.

## Why OBS can't see it

- The window uses Windows' **exclude-from-capture** flag (`SetWindowDisplayAffinity`), so OBS Display Capture,
  Snipping Tool, Teams, Zoom, Discord and similar tools all leave it out. In the recording you see what's behind it.
- It has **no taskbar button** and doesn't appear in Alt+Tab, so nothing gives it away in a full-screen recording.
- The status bar at the bottom says **"hidden from OBS"** so you can check it's working.

## Tips

- Do a 5-second test recording first and watch it back to make sure the window doesn't appear.
- If you never want the mouse in the video at all, untick **Capture Cursor** in OBS's Display Capture properties.
- `hidden_prompter.pyw --capturable` turns the hiding off, if you ever want to compare.
- Needs Windows 10 (version 2004 or newer) or Windows 11, plus Python. Both are already on this PC.
- If a shortcut does nothing, another program (Discord, NVIDIA overlay, Voicemeeter, a mic-mute tool…) has claimed
  it first. The status bar names any taken shortcuts for a few seconds after the prompter starts.
