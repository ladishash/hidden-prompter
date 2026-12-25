# Hidden Prompter

A teleprompter window for Windows that you can see but OBS can't.

| What you see | What gets recorded |
|---|---|
| ![The prompter open next to a worksheet](docs/what-you-see.png) | ![The same screen in a capture, without the prompter](docs/what-gets-recorded.png) |

Both pictures show the same screen. The worksheet and script are made up for the photos.

## Install

You need Windows 11 or Windows 10 (version 2004 or newer), plus [Python](https://www.python.org/downloads/).
When you install Python, tick **Add python.exe to PATH**. There are no other packages to install.

1. Download the zip from the [latest release](https://github.com/ladishash/hidden-prompter/releases/latest) and
   extract it.
2. Double-click **`Start Hidden Prompter.bat`**.

## Record with it

![Edit mode, with the toolbar at the top](docs/edit-mode.png)

1. Copy your script from anywhere (Claude, a doc) and paste it into the window with Ctrl+V or **Paste**.
2. Move and resize the window however you like. **Ctrl+Alt+C** or **Near camera** puts it at the top center of
   the screen, right under the webcam, so you look toward the lens while you read. Press it again to put the
   window back.
3. Press **Ctrl+Alt+L** to switch to read mode.
4. Start OBS and record. The [hotkeys](#hotkeys) work from any app.

In read mode the mouse goes straight through the window to whatever is behind it. The cursor never changes over
the script, and you can keep clicking and scrolling your other app.

The scroll wheel is the exception: with the pointer over the script, it scrolls the script and leaves the app
behind alone. Hold **Ctrl+Alt** while turning the wheel to scroll the script from anywhere on screen.

The line you're on stays bright and the rest is dimmed, so you can glance at a PDF and find your place again.

### Pasted text gets tidied

Math and Markdown are cleaned up when you paste. `$\rho = \frac{m}{V} = 880\ \text{kg/m}^3$` becomes
`ρ = m/V = 880 kg/m³`, `**bold**` shows as bold, and the `##` and `**` symbols are hidden in read mode. Click
**Tidy** to clean up text that's already in the window. Ctrl+Z undoes it.

Lines that start with `#`, or with something like "Problem 1", "Soal 2", "Nomor 3" or "Question 4", become blue
section headings you can jump between.

## Scripts with a table

Some scripts are a table, with one column for what to show and one for what to say (Tunjukkan | Ucapkan). Select
the table in Word, Google Docs, a web page or a chat and paste it like any other script. Every row becomes:

```
[Excel, sheet Data. Klik A1]                  <- yellow cue: what to show, don't read it out loud
Ini data mentahnya. Satu baris berisi ...     <- white: what to say
```

- In read mode, a cue and its speech light up together, and Ctrl+Alt+↓ / ↑ goes row by row. The next cue is
  already visible below, dimmed, so you know where to go next.
- Column titles decide what's what. "Ucapkan", "Naskah", "Narasi", "Dialog", "Say", "Script" and similar titles
  mark what you say, and every other column goes into the cue. In a two-column table without titles, the left
  column is the cue and the right one is the speech.
- Lines around the table that start with "Siapkan:" or "Catatan:" also become cues.
- To write a cue yourself, put a line in [square brackets].

## Follow mode

![Follow mode, with the script in a small column beside the mouse pointer](docs/follow-mode.png)

Press **Ctrl+Alt+T** (T for track) or click **Follow**. The prompter shrinks to a narrow column that stays right
beside your mouse pointer, with the line you're reading level with it. The column is a bit taller than it is wide
and fits about 4-5 words per line.

Point at the part of the page you're explaining and your next words are right there. Your eyes stay on the
document, so in the video it looks like you're reading your own work.

- The column sits to the right of the pointer so it doesn't cover the lines you're about to explain. Near the
  right edge of the screen it moves to the left.
- The pointer never lands on the column, so you can still scroll and click the PDF. In the recording, it just
  looks like you're pointing at the page.
- Small wiggles, like circling an equation while you talk, don't move the column. It glides along when you move to
  another part of the page.
- Ctrl+Alt+↓ goes through a long paragraph one line at a time, then on to the next one. Hold Ctrl+Alt and turn the
  wheel to scroll smoothly.
- Press Ctrl+Alt+T again to put the normal window back where it was. Ctrl+Alt+L (edit mode) also ends follow mode.

To make it look natural:

- Glance at the column, take in a phrase, then look at the page and say it. Short glances look like you're
  checking your work. Long stares look like reading.
- Keep the lines short so your eyes barely move sideways. Ctrl+Alt+= / - changes the text size.
- Press Ctrl+Alt+[ to make the column more see-through if you want to see the handwriting underneath.
- To change the column's size, edit `FOLLOW_WIDTH` (share of the screen width) or `FOLLOW_TALL` (height ÷ width)
  near the top of `hidden_prompter.pyw`.

## Hotkeys

| Keys | What it does |
|---|---|
| Ctrl+Alt+L | Lock (read mode, click-through) / unlock (edit mode) |
| Ctrl+Alt+↓ / ↑ | Next / previous line to read |
| Ctrl+Alt+N / B | Next / previous problem (section heading) |
| Ctrl+Alt+F | Reading focus on / off (when off, ↓ / ↑ just scroll) |
| Ctrl+Alt+T | Follow mode on / off (Ctrl+Alt+M also works if no other app uses it) |
| Ctrl+Alt+C | Move under the webcam / put the window back (same as **Near camera** / **Restore**) |
| Ctrl+Alt+PgDn / PgUp | Scroll a page |
| Ctrl+Alt+Home | Back to the top |
| Ctrl+Alt+P | Start / pause auto-scroll |
| Ctrl+Alt+→ / ← | Auto-scroll faster / slower |
| Ctrl+Alt+= / - | Bigger / smaller text |
| Ctrl+Alt+] / [ | Less / more see-through |
| Ctrl+Alt+H | Hide / show the window |
| Ctrl+Alt+Q | Quit |

If a shortcut does nothing, another program (Discord, NVIDIA overlay, Voicemeeter, a mic-mute tool) has probably
claimed it first. The status bar names any taken shortcuts for a few seconds after the prompter starts.

## Why OBS can't see it

The window uses Windows' exclude-from-capture flag (`SetWindowDisplayAffinity`). OBS Display Capture, Snipping
Tool, Teams, Zoom, Discord and similar tools leave it out and record whatever is behind it. It also has no taskbar
button and doesn't show up in Alt+Tab, so nothing gives it away in a full-screen recording.

The status bar at the bottom says "hidden from OBS" when it's working. Still, record a 5-second test first and
watch it back to make sure the window doesn't appear.

If you don't want the mouse in the video at all, untick **Capture Cursor** in OBS's Display Capture properties. To
turn the hiding off and compare, run `hidden_prompter.pyw --capturable`.

## Where your script is saved

Your script and settings are saved automatically in `%APPDATA%\HiddenPrompter\`.

## License

[MIT](LICENSE)
