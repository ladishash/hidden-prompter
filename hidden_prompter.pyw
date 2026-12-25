"""
Hidden Prompter - a teleprompter window that OBS / screen recorders can't see.

How it hides:
  * SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) -> the window is left out of
    every screen capture (OBS Display Capture, Win+Shift+S, Teams/Zoom/Discord share).
    You still see it on your monitor.
  * Tool-window style -> no taskbar button and no Alt+Tab entry, so nothing about it
    shows up in a full-screen recording.
  * READ mode makes the window click-through: the mouse never "touches" it, so the
    cursor never changes shape over it and you can keep using whatever is behind it.
    The scroll wheel still works: while the pointer is over the locked window, wheel
    turns scroll the script (and are NOT passed to the app behind). Clicks still pass
    through and the cursor shape is still decided by the app behind. Hold Ctrl+Alt
    while turning the wheel to scroll the script from anywhere on screen.

Global hotkeys (work from any app, even while recording):
  Ctrl+Alt+L            lock / unlock  (READ mode = click-through, EDIT mode = paste/edit)
  Ctrl+Alt+Down / Up    next / previous line to read (just scrolls when focus is off)
  Ctrl+Alt+N / B        jump to next / previous problem (lines starting with # or
                        "Problem 1", "Soal 2", "Nomor 3", ...)
  Ctrl+Alt+F            reading focus on/off (light up the current line, dim the rest)
  Ctrl+Alt+C            snap under the webcam / restore the previous position
  Ctrl+Alt+T (or M)     follow mode: a small column that rides right beside the mouse pointer
  Ctrl+Alt+PgDn / PgUp  scroll a page
  Ctrl+Alt+Home         jump to top
  Ctrl+Alt+P            start / pause auto-scroll
  Ctrl+Alt+Right / Left auto-scroll faster / slower
  Ctrl+Alt+= / -        bigger / smaller text
  Ctrl+Alt+] / [        more / less opaque
  Ctrl+Alt+H            hide / show the window
  Ctrl+Alt+Q            quit

Scripts written as a table (what to show | what to say) can be pasted straight from Word,
Google Docs or a chat: each row becomes a yellow [cue] line with its speech right below it.

Run with --capturable to turn the hiding OFF (handy to test that the hiding works).
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import re
import sys
import threading
import tkinter as tk
from html.parser import HTMLParser
from tkinter import filedialog, font as tkfont

# ----------------------------------------------------------------------------- Win32

try:  # crisp text on high-DPI screens
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LONG_PTR = ctypes.c_ssize_t
user32.GetWindowLongPtrW.restype = LONG_PTR
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = LONG_PTR
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, LONG_PTR]
user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.SetWindowDisplayAffinity.restype = wt.BOOL
user32.GetWindowDisplayAffinity.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowDisplayAffinity.restype = wt.BOOL
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
WDA_NONE = 0x0
WDA_MONITOR = 0x1
WDA_EXCLUDEFROMCAPTURE = 0x11
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x1, 0x2, 0x4, 0x10, 0x20
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000

WH_MOUSE_LL = 14
WM_MOUSEWHEEL = 0x020A
VK_CONTROL, VK_MENU = 0x11, 0x12


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(wt.LPARAM, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = wt.LPARAM
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.GetModuleHandleW.restype = wt.HMODULE


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]


def work_area(x, y):
    """Usable area (no taskbar) of the monitor that contains (x, y)."""
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    user32.GetMonitorInfoW(user32.MonitorFromPoint(wt.POINT(x, y), 2), ctypes.byref(mi))
    return mi.rcWork


user32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wt.UINT
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.OpenClipboard.argtypes = [wt.HWND]
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalSize.argtypes = [wt.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t


def clipboard_html():
    """The clipboard's HTML version ("" if there is none). Tk can only read plain text, which
    loses the table cells; Word, Excel, Google Docs and browsers all put HTML next to it."""
    fmt = user32.RegisterClipboardFormatW("HTML Format")
    if not user32.IsClipboardFormatAvailable(fmt) or not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(fmt)
        ptr = kernel32.GlobalLock(handle) if handle else None
        if not ptr:
            return ""
        try:
            raw = ctypes.string_at(ptr, kernel32.GlobalSize(handle))
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
    raw = raw.split(b"\0", 1)[0]
    return raw[max(raw.find(b"<"), 0):].decode("utf-8", "replace")  # skip the "StartHTML:..." header


CAPTURABLE = "--capturable" in sys.argv

# ----------------------------------------------------------------------------- storage

DATA_DIR = os.environ.get("HIDDEN_PROMPTER_DIR") or \
    os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "HiddenPrompter")
SCRIPT_FILE = os.path.join(DATA_DIR, "script.txt")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
DEFAULTS = {
    "geometry": "620x760+60+60",
    "font_size": 20,
    "font_family": "Segoe UI",
    "alpha": 0.92,
    "speed": 40,  # auto-scroll pixels per second
    "focus": True,  # in READ mode, light up the paragraph you're reading and dim the rest
}
READ_LINE = 0.28  # the "reading line" sits this far down the window
FOLLOW_GAP = 80   # follow mode: px between the pointer and the column (pointer never ends up on it)
FOLLOW_DEAD_X, FOLLOW_DEAD_Y = 60, 50  # small pointer wiggles inside this box don't move the column
FOLLOW_WIDTH = 0.20   # column width, as a share of the screen width
FOLLOW_TALL = 1.15    # column height = width x this (a bit taller than wide)

WELCOME = """# Hidden Prompter

Paste your script here (Ctrl+V). Math like $\\rho = \\frac{m}{V}$ and **bold** is cleaned up automatically.

This window is invisible to OBS and other screen recorders, but you can see it.

When you're ready to record, press Ctrl+Alt+L (or click "Read mode").
The window becomes click-through, and the line you're reading lights up.

# Scripts with a table
[Lines in square brackets are cues: what to show or point at. Don't read them out loud.]
Paste a table with a "Tunjukkan" and an "Ucapkan" column and every row turns into a cue plus its speech.

# Moving around
Ctrl+Alt+Down / Up: next / previous line.
Ctrl+Alt+N / B: next / previous problem (any line starting with # or "Problem 1", "Soal 2", ...).
Mouse wheel over this window, or Ctrl+Alt+P for auto-scroll.

Press Ctrl+Alt+L again to come back here and edit.
"""


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


# ----------------------------------------------------------------------------- tidy text
# Turns what Claude/ChatGPT usually produce (Markdown + LaTeX math) into something easy
# to read out loud:  $\rho = \frac{m}{V} = 880\ \text{kg/m}^3$  ->  ρ = m/V = 880 kg/m³

GREEK = dict(alpha="α", beta="β", gamma="γ", Gamma="Γ", delta="δ", Delta="Δ", epsilon="ε",
             varepsilon="ε", zeta="ζ", eta="η", theta="θ", Theta="Θ", vartheta="θ", kappa="κ",
             lambda_="λ", Lambda="Λ", mu="μ", nu="ν", xi="ξ", pi="π", Pi="Π", rho="ρ", sigma="σ",
             Sigma="Σ", tau="τ", phi="φ", varphi="φ", Phi="Φ", chi="χ", psi="ψ", Psi="Ψ",
             omega="ω", Omega="Ω")
GREEK["lambda"] = GREEK.pop("lambda_")
SYMBOLS = dict(times="×", cdot="·", div="÷", approx="≈", neq="≠", ne="≠", leq="≤", le="≤",
               geq="≥", ge="≥", pm="±", mp="∓", to="→", rightarrow="→", Rightarrow="⇒",
               leftarrow="←", implies="⇒", iff="⇔", infty="∞", partial="∂", nabla="∇", int="∫",
               oint="∮", sum="Σ", prod="Π", degree="°", circ="°", propto="∝", sim="~",
               ldots="…", dots="…", cdots="⋯", therefore="∴", because="∵", perp="⊥",
               parallel="∥", angle="∠", hbar="ħ", ell="ℓ", quad="  ", qquad="    ",
               percent="%", sin="sin", cos="cos", tan="tan", ln="ln", log="log", exp="exp",
               max="max", min="min", lim="lim")
SUP = str.maketrans("0123456789+-−=()niax", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿⁱᵃˣ")
SUB = str.maketrans("0123456789+-−=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ")
SUP_OK = set("0123456789+-−=()niax")
SUB_OK = set("0123456789+-−=()aeoxhklmnpst")


def _group(s, i):
    """s[i] should be '{' -> (content, index after the matching '}'). Otherwise one char/command."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] != "{":
        if s[i] == "\\":
            m = re.match(r"\\[A-Za-z]+", s[i:])
            if m:
                return m.group(0), i + len(m.group(0))
        return s[i], i + 1
    depth, j = 0, i
    while j < len(s):
        depth += {"{": 1, "}": -1}.get(s[j], 0)
        if depth == 0:
            return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _wrap(x):
    x = x.strip()
    return x if re.fullmatch(r"[\w.·²³⁰-⁹₀-₉ρμνγσπθωλαβδ°]+|\(.*\)", x) else f"({x})"


def tex_to_text(s):
    s = re.sub(r"\\(left|right|displaystyle|textstyle|big|Big|bigg|Bigg)\b", "", s)
    s = re.sub(r"\\[,;:!]|~", " ", s).replace("\\ ", " ").replace("\\%", "%")
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+)", s[i:])
            if not m:
                out.append(s[i + 1:i + 2]); i += 2; continue
            name, i = m.group(1), i + len(m.group(0))
            if name in ("frac", "dfrac", "tfrac"):
                a, i = _group(s, i); b, i = _group(s, i)
                out.append(f"{_wrap(tex_to_text(a))}/{_wrap(tex_to_text(b))}")
            elif name == "sqrt":
                a, i = _group(s, i)
                a = tex_to_text(a).strip()
                out.append(f"√{a}" if len(a) == 1 else f"√({a})")
            elif name in ("text", "mathrm", "mathbf", "mathit", "textbf", "textit", "operatorname",
                          "mathsf", "vec", "hat", "bar", "overline", "boldsymbol", "unit", "mathrm"):
                a, i = _group(s, i)
                inner = tex_to_text(a)
                out.append(inner + ("⃗" if name == "vec" and len(inner) == 1 else ""))
            elif name in GREEK:
                out.append(GREEK[name])
                if name in ("Delta", "delta") and s[i:i + 1] == " ":
                    i += 1  # "\Delta P" -> "ΔP"
            elif name in SYMBOLS:
                out.append(SYMBOLS[name])
            else:
                out.append(name)
        elif c in "^_":
            a, i = _group(s, i + 1)
            a = tex_to_text(a).strip()
            ok, table = (SUP_OK, SUP) if c == "^" else (SUB_OK, SUB)
            if a and all(ch in ok for ch in a):
                out.append(a.translate(table))
            elif c == "^":
                out.append("^" + (a if len(a) == 1 else f"({a})"))
            else:
                out.append("_" + a)
        elif c in "{}":
            i += 1
        else:
            out.append(c); i += 1
    return re.sub(r"[ \t]{2,}", " ", "".join(out))


MATH_RE = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\w)",
                     re.S)


# --- tables: "Tunjukkan | Ucapkan" rows -> "[what to show]" with the speech on the next line

CUE_RE = re.compile(r"^\s*\[[^\[\]]+\]\s*$")  # a whole line in square brackets
_CUE_HEAD = re.compile(r"tunjuk|tampil|layar|aksi|lakukan|gerak|visual|\bshow|\bpoint|screen|action|\bdo\b", re.I)
_SAY_HEAD = re.compile(r"ucap|naskah|narasi|bicara|\bkata|dialog|dibaca|bacakan|\bsay|speak|speech|script|"
                       r"narrat|voice", re.I)
_PREP_LINE = re.compile(r"^(siapkan|persiapan|catatan|prepare|notes?)\s*:", re.I)
_MD_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


def is_cue(line):
    return bool(CUE_RE.match(line))


def as_cue(s):
    return "[" + s.replace("[", "(").replace("]", ")").strip() + "]"


def script_table(rows, guess=False):
    """Rows (cells = lists of paragraphs) -> text lines, or None if it isn't a show/say table.

    The header row tells which column is spoken; all other columns become the cue. With
    guess=True, a two-column table without any header row counts too: left = cue, right = speech."""
    if not rows:
        return None
    head = [" ".join(c).replace("**", "").strip() for c in rows[0]]
    width = len(head)
    say = [i for i, h in enumerate(head) if len(h) <= 40 and _SAY_HEAD.search(h)]
    cue = [i for i, h in enumerate(head) if len(h) <= 40 and _CUE_HEAD.search(h) and i not in say]
    if not say and cue and width - len(cue) == 1:
        say = [i for i in range(width) if i not in cue]
    if say:
        body = [r for r in rows if r != rows[0]]  # Word can repeat the header row on every page
    else:
        titles = all(re.fullmatch(r"\*\*[^*]+\*\*", " ".join(c)) for c in rows[0])
        if not (guess and width == 2 and not titles):
            return None
        say, body = [1], rows
    out = []
    for row in body:
        if len(row) == 1:  # one cell across the whole table: a title or a remark
            out += row[0] + [""]
            continue
        show = " · ".join(" ".join(c) for i, c in enumerate(row) if i not in say and any(c))
        speech = [p for i, c in enumerate(row) if i in say for p in c]
        out += ([as_cue(show)] if show else []) + speech + [""]
    return out


def tables_to_cues(text):
    """Show/say tables in plain text: Markdown (| a | b |) or tab-separated with a header row."""
    lines, out, i, found = text.split("\n"), [], 0, False
    while i < len(lines):
        j, block = i, None
        if "|" in lines[i] and i + 1 < len(lines) and _MD_RULE.match(lines[i + 1]):
            rows = []
            while j < len(lines) and "|" in lines[j]:
                if j != i + 1:
                    cells = re.split(r"(?<!\\)\|", re.sub(r"^\||(?<!\\)\|$", "", lines[j].strip()))
                    rows.append([[p.strip() for p in re.split(r"<br\s*/?>", c) if p.strip()] for c in cells])
                j += 1
            block = script_table(rows)
        elif "\t" in lines[i]:
            rows = []
            while j < len(lines) and "\t" in lines[j]:
                rows.append([[c.strip()] if c.strip() else [] for c in lines[j].split("\t")])
                j += 1
            block = script_table(rows)
        if block is None:
            out.append(lines[i])
            i += 1
        else:
            out += [""] + block
            i, found = j, True
    return "\n".join(as_cue(ln) if found and _PREP_LINE.match(ln) else ln for ln in out)


class _HtmlScript(HTMLParser):
    """Collects paragraphs (str) and tables (lists of rows) from copied HTML into self.out."""
    BLOCKS = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "td", "th"}
    SKIP = {"head", "style", "script", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.prefix = [], [], ""
        self.skip = self.depth = 0
        self.bold = []  # one entry per open inline tag: does it turn bold on?
        self.cell = None

    def flush(self):
        s = "".join(self.buf)
        self.buf = ["\x01"] if any(b for _t, b in self.bold) else []
        if self.buf:
            s += "\x02"
        s = re.sub(r"\s+", " ", s)
        s = re.sub(r"\x02(\s*)\x01", r"\1", s)
        s = re.sub(r"\x01(\s*)(.*?)(\s*)\x02", lambda m: f"{m[1]}**{m[2]}**{m[3]}" if m[2] else " ", s)
        s = re.sub(r"^[·§] ", "• ", s.strip())  # Word's bullet characters
        if s:
            if self.cell is not None:
                self.cell.append(s)
            else:
                self.out.append("## " + s.replace("**", "") if self.prefix else s)

    def handle_starttag(self, tag, attrs):
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "br":
            self.flush()
        elif tag in ("b", "strong", "span"):
            weight = re.search(r"font-weight:(\w+)", style)
            on = weight[1] in ("bold", "600", "700", "800", "900") if weight else tag != "span"
            if on and not any(b for _t, b in self.bold):
                self.buf.append("\x01")
            self.bold.append((tag, on))
        elif tag in self.BLOCKS:
            self.flush()
            if tag == "table":
                self.depth += 1
                if self.depth == 1:
                    self.rows, self.carry = [], {}
            elif self.depth == 1 and tag == "tr":
                self.rows.append([])
            elif self.depth == 1 and tag in ("td", "th") and self.rows:
                self.add_carried()
                self.cell = []
                span = dict(attrs).get("rowspan") or "1"
                if span.isdigit() and int(span) > 1:
                    self.carry[len(self.rows[-1])] = int(span) - 1
                self.rows[-1].append(self.cell)
            elif tag[0] == "h" and self.cell is None:
                self.prefix = "## "

    def add_carried(self):
        """Empty cells where a merged cell from an earlier row reaches into this one."""
        row = self.rows[-1]
        while self.carry.get(len(row), 0) > 0 and len(self.rows) > 1:
            self.carry[len(row)] -= 1
            row.append([])

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in ("b", "strong", "span"):
            if self.bold and self.bold[-1][0] == tag:
                was = self.bold.pop()[1]
                if was and not any(b for _t, b in self.bold):
                    self.buf.append("\x02")
        elif tag in self.BLOCKS:
            self.flush()
            if tag[0] == "h":
                self.prefix = ""
            elif self.depth == 1 and tag in ("td", "th"):
                self.cell = None
            elif self.depth == 1 and tag == "tr" and self.rows:
                self.add_carried()
            elif tag == "table" and self.depth:
                self.depth -= 1
                if self.depth == 0:
                    self.cell = None
                    self.out.append([r for r in self.rows if any(r)])

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def html_to_script(html):
    """Copied HTML -> script text, or "" when it holds no show/say table (plain paste is fine then)."""
    if "<table" not in html.lower():
        return ""
    reader = _HtmlScript()
    reader.feed(html)
    reader.close()
    reader.flush()
    out, found = [], False
    for item in reader.out:
        if isinstance(item, str):
            out += [as_cue(item) if _PREP_LINE.match(item) else item, ""]
            continue
        block = script_table(item, guess=True)
        found = found or block is not None
        out += block if block is not None else [" · ".join(" ".join(c) for c in row) for row in item] + [""]
    return "\n".join(out) if found else ""


def tidy(text):
    text = tables_to_cues(text.replace("\r\n", "\n"))
    text = MATH_RE.sub(lambda m: tex_to_text(next(g for g in m.groups() if g is not None)).strip(), text)
    lines = []
    for ln in text.split("\n"):
        if re.fullmatch(r"\s*([-*_])\1{2,}\s*", ln):  # horizontal rule
            ln = ""
        ln = re.sub(r"^(\s*)[-*+]\s+", r"\1• ", ln)        # bullets
        ln = re.sub(r"`([^`]+)`", r"\1", ln)                 # inline code
        ln = re.sub(r"(?<![*\w])\*(?![\s*])([^*\n]+?)(?<![\s*])\*(?![*\w])", r"\1", ln)  # *italic*
        ln = re.sub(r"^\s*>\s?", "", ln)                     # quotes
        lines.append(ln.rstrip())
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


_NUMBERED_HEAD = re.compile(
    r"^(\*\*)?\s*(problem|question|soal|nomor|no\.|part|bagian|step|langkah)\s*\d+[a-z]?\b"
    r"(\s*[—–:\-.)]|\s*\*\*|\s*$)", re.I)
_LABEL_HEAD = re.compile(
    r"^(\*\*)?\s*(pembuka|penutup|pendahuluan|kesimpulan|penyelesaian|jawaban|introduction|intro|"
    r"opening|closing|conclusion|solution|answer)\s*:?\s*(\*\*)?\s*$", re.I)


def is_heading(line):
    """A real section title, not a spoken sentence that happens to start with 'Soal 1 ...'.

    Heading if:  '# anything'  |  short 'Soal 1 — Title' / 'Problem 2:' / 'Soal 3' style line
              |  a label alone on its line ('Pembuka', 'Penutup', 'Kesimpulan:')
    """
    s = line.strip()
    if re.match(r"#+\s", s):
        return True
    if not s or len(s) > 70:
        return False
    return bool(_NUMBERED_HEAD.match(s) or _LABEL_HEAD.match(s))


# ----------------------------------------------------------------------------- hotkeys

HOTKEYS = {
    # id: (vk, repeat_allowed, action)
    1: (0x4C, False, "lock"),         # L
    2: (0x28, True, "down"),          # Down
    3: (0x26, True, "up"),            # Up
    4: (0x22, True, "page_down"),     # PgDn
    5: (0x21, True, "page_up"),       # PgUp
    6: (0x24, False, "top"),          # Home
    7: (0x50, False, "play"),         # P
    8: (0x27, True, "faster"),        # Right
    9: (0x25, True, "slower"),        # Left
    10: (0xBB, True, "font_up"),      # =/+
    11: (0xBD, True, "font_down"),    # -
    12: (0xDD, True, "alpha_up"),     # ]
    13: (0xDB, True, "alpha_down"),   # [
    14: (0x48, False, "hide"),        # H
    15: (0x51, False, "quit"),        # Q
    16: (0x4E, False, "next_section"),  # N
    17: (0x42, False, "prev_section"),  # B
    18: (0x46, False, "focus"),         # F
    19: (0x43, False, "camera"),        # C
    20: (0x54, False, "follow"),        # T  (track the pointer; not G, Google Drive's search uses Ctrl+Alt+G)
    21: (0x4D, False, "follow"),        # M  (second key; often taken by mic-mute shortcuts)
}
KEY_NAMES = {0x28: "Down", 0x26: "Up", 0x22: "PgDn", 0x21: "PgUp", 0x24: "Home", 0x27: "Right", 0x25: "Left",
             0xBB: "=", 0xBD: "-", 0xDD: "]", 0xDB: "["}


class HotkeyThread(threading.Thread):
    """Registers global hotkeys on its own thread and forwards presses to a queue."""

    def __init__(self, q):
        super().__init__(daemon=True)
        self.q = q
        self.thread_id = None
        self.failed = []
        self.ready = threading.Event()
        # set by the UI thread: wheel is only captured while locked and visible
        self.wheel_hwnd = None
        self.wheel_active = False
        self._hook = None
        self._proc = HOOKPROC(self._mouse_proc)  # keep a reference alive

    def _mouse_proc(self, n_code, w_param, l_param):
        if n_code == 0 and w_param == WM_MOUSEWHEEL and self.wheel_active and self.wheel_hwnd:
            info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            r = wt.RECT()
            user32.GetWindowRect(self.wheel_hwnd, ctypes.byref(r))
            over = r.left <= info.pt.x < r.right and r.top <= info.pt.y < r.bottom
            chord = (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000) and (user32.GetAsyncKeyState(VK_MENU) & 0x8000)
            if over or chord:
                delta = ctypes.c_short((info.mouseData >> 16) & 0xFFFF).value
                self.q.put(("wheel", delta))
                return 1  # swallow: the app behind doesn't scroll
        return user32.CallNextHookEx(self._hook, n_code, w_param, l_param)

    def run(self):
        self.thread_id = kernel32.GetCurrentThreadId()
        self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not self._hook:
            self.failed.append("scroll wheel")
        works, taken = set(), []
        for hk_id, (vk, repeat, action) in HOTKEYS.items():
            mods = MOD_CONTROL | MOD_ALT | (0 if repeat else MOD_NOREPEAT)
            if user32.RegisterHotKey(None, hk_id, mods, vk):
                works.add(action)
            else:
                taken.append((action, "Ctrl+Alt+" + KEY_NAMES.get(vk, chr(vk))))
        # only complain about actions that have no working key at all
        self.failed += [f"{key} ({action})" for action, key in taken if action not in works]
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.q.put(HOTKEYS.get(msg.wParam, (0, 0, None))[2])
        for hk_id in HOTKEYS:
            user32.UnregisterHotKey(None, hk_id)
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)


# ----------------------------------------------------------------------------- app

BG = "#121417"
FG = "#ECEFF4"
DIM = "#8A93A3"
ACCENT = "#5AA9FF"
BAR = "#1C2026"
CUE, CUE_DIM = "#FFC857", "#8F7640"


class Prompter:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.s = load_settings()
        self.locked = False
        self.playing = False
        self.hidden = False
        self.following = False
        self.follow_restore = None
        self._anchor = self._pos = None
        self._scroll_acc = 0.0
        self._save_job = None
        self._status_job = None

        self.root = tk.Tk()
        self.root.title("Hidden Prompter")
        self.root.configure(bg=BG)
        self.root.geometry(self.s["geometry"])
        self.root.minsize(280, 200)
        self.root.attributes("-topmost", True)
        self.root.attributes("-toolwindow", True)  # no taskbar button / Alt+Tab
        self.root.attributes("-alpha", self.s["alpha"])
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.body_font = tkfont.Font(family=self.s["font_family"], size=self.s["font_size"])
        self.head_font = tkfont.Font(family=self.s["font_family"],
                                     size=int(self.s["font_size"] * 1.25), weight="bold")

        cue_size = self.cue_size()
        self.cue_font = tkfont.Font(family=self.s["font_family"], size=cue_size)
        self.cue_bold_font = tkfont.Font(family=self.s["font_family"], size=cue_size, weight="bold")

        # toolbar (edit mode only)
        self.toolbar = tk.Frame(self.root, bg=BAR)
        btn = dict(bg="#2A3039", fg=FG, activebackground="#38404B", activeforeground=FG,
                   relief="flat", bd=0, padx=10, pady=4, font=("Segoe UI", 10), cursor="hand2")
        self.bold_font = tkfont.Font(family=self.s["font_family"], size=self.s["font_size"], weight="bold")
        buttons = [
            ("Open", self.open_file, "Open a .txt / .md file"),
            ("Paste", self.paste_replace, "Replace everything with the clipboard (tidied)"),
            ("Tidy", self.tidy_current, "Turn Markdown/LaTeX ($\\frac{m}{V}$, **bold**) into easy-to-read text"),
            ("Clear", self.clear, None),
            ("A−", lambda: self.change_font(-2), None),
            ("A+", lambda: self.change_font(+2), None),
            ("Near camera", self.snap_near_camera, "Move the window to the top-center of the screen, "
                                                   "right under the webcam, so you look at the lens while reading"),
            ("Follow", self.toggle_follow, "Read mode as a small column that rides right beside the mouse pointer"),
        ]
        self.buttons = {}
        for i, (label, cmd, _tip) in enumerate(buttons):
            b = tk.Button(self.toolbar, text=label, command=cmd, **btn)
            b.pack(side="left", padx=((8 if i == 0 else 3), 3), pady=6)
            self.buttons[label] = b
        self.camera_btn = self.buttons["Near camera"]
        if self.s.get("restore_geometry"):
            self.camera_btn.configure(text="Restore")
        lock_btn = dict(btn, bg=ACCENT, fg="#0B1220", activebackground="#7DBBFF")
        tk.Button(self.toolbar, text="Read mode ▶", command=self.toggle_lock,
                  **lock_btn).pack(side="right", padx=8)

        # script
        self.text = tk.Text(self.root, bg=BG, fg=FG, insertbackground=FG, font=self.body_font,
                            wrap="word", relief="flat", bd=0, padx=28, pady=8,
                            spacing1=2, spacing2=4, spacing3=10, undo=True,
                            selectbackground="#2E4A6B", highlightthickness=0,
                            yscrollcommand=self.on_scroll)
        # tag priority = creation order (later wins)
        self.text.tag_configure("focus_bg", background="#1A2330")
        self.text.tag_configure("focus", foreground=FG)
        self.text.tag_configure("heading", font=self.head_font, foreground=ACCENT, spacing1=14)
        self.text.tag_configure("cue", font=self.cue_font, foreground=CUE, spacing1=8, spacing3=2)
        self.text.tag_configure("cue_on", foreground=CUE)
        self.text.tag_configure("bold", font=self.bold_font)
        self.text.tag_configure("cue_bold", font=self.cue_bold_font)
        self.text.tag_configure("mdmark", elide=False)
        self.text.tag_configure("pad_top")
        self.text.tag_configure("pad_bottom")

        # status line
        self.status = tk.Label(self.root, bg=BAR, fg=DIM, anchor="w", font=("Segoe UI", 9), padx=10, pady=3)

        self.toolbar.pack(side="top", fill="x")
        self.status.pack(side="bottom", fill="x")
        self.text.pack(side="top", fill="both", expand=True)

        try:
            with open(SCRIPT_FILE, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception:
            content = WELCOME
        self.text.insert("1.0", content)
        self.text.edit_reset()
        self.highlight()
        self.text.bind("<<Modified>>", self.on_modified)
        self.text.bind("<Control-o>", lambda e: (self.open_file(), "break")[1])
        self.text.bind("<<Paste>>", self.on_paste)
        self.text.bind("<Configure>", lambda e: self.update_padding())

        self.root.update_idletasks()
        self.root.deiconify()
        self.root.update()
        self.hwnd = int(self.root.wm_frame(), 16)
        self.apply_window_styles()

        self.q = queue.Queue()
        self.hk = HotkeyThread(self.q)
        self.hk.wheel_hwnd = self.hwnd
        self.hk.start()
        self.hk.ready.wait(2)
        if self.hk.failed:
            self.flash("⚠ Used by another app, won't work here: " + ", ".join(self.hk.failed), 15000)
        else:
            self.update_status()

        self.root.after(20, self.poll_hotkeys)
        self.root.after(1500, self.watchdog)
        self.last_tick = None

    # ---------------------------------------------------------------- window styles
    def apply_window_styles(self):
        ex = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        new = (ex | WS_EX_TOOLWINDOW | WS_EX_LAYERED) & ~WS_EX_APPWINDOW
        if self.locked:
            new |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
        else:
            new &= ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
        if getattr(self, "hk", None):
            self.hk.wheel_active = self.locked and not self.hidden
        if new != ex:
            user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, new)
            user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        self.apply_affinity()

    def apply_affinity(self):
        want = WDA_NONE if CAPTURABLE else WDA_EXCLUDEFROMCAPTURE
        cur = wt.DWORD(0xFFFF)
        user32.GetWindowDisplayAffinity(self.hwnd, ctypes.byref(cur))
        if cur.value != want:
            if not user32.SetWindowDisplayAffinity(self.hwnd, want) and want != WDA_NONE:
                # very old Windows 10: fall back to "shows as black box" instead of hidden
                user32.SetWindowDisplayAffinity(self.hwnd, WDA_MONITOR)

    def capture_state(self):
        cur = wt.DWORD(0)
        user32.GetWindowDisplayAffinity(self.hwnd, ctypes.byref(cur))
        return {WDA_EXCLUDEFROMCAPTURE: "hidden from OBS", WDA_MONITOR: "shows as black in OBS",
                WDA_NONE: "VISIBLE to OBS"}.get(cur.value, "?")

    def watchdog(self):
        # Tk occasionally rebuilds the frame's styles (e.g. after alpha/topmost changes);
        # keep re-asserting so the window can never silently become capturable.
        try:
            self.apply_window_styles()
            self.root.attributes("-topmost", True)
        finally:
            self.root.after(1500, self.watchdog)

    # ---------------------------------------------------------------- modes
    def toggle_lock(self):
        self.locked = not self.locked
        top_line = self.text.index("@1,1")
        if self.locked:
            self.save_now()
            self.text.configure(state="disabled", cursor="arrow")
            self.toolbar.pack_forget()
            self.root.focus_set()
        else:
            self.stop_follow()  # can't edit a window that runs away from the pointer
            self.text.configure(state="normal", cursor="xterm")
            self.toolbar.pack(side="top", fill="x", before=self.text)
            self.playing = False
        self.apply_read_look()
        self.text.yview(top_line)
        self.apply_window_styles()
        self.update_status()

    def apply_read_look(self):
        """READ mode: hide Markdown symbols, dim everything but the paragraph being read."""
        reading = self.locked
        self.text.tag_configure("mdmark", elide=reading)
        focus = reading and self.s.get("focus", True)
        self.text.configure(fg=("#6E7787" if focus else FG))
        self.text.tag_configure("cue", foreground=(CUE_DIM if focus else CUE))
        self.update_padding()
        self.update_focus()

    def update_padding(self):
        # empty room above the first and below the last paragraph so every paragraph can
        # reach the reading line
        h = max(self.text.winfo_height(), 100)
        on = self.locked
        self.text.tag_configure("pad_top", spacing1=int(h * READ_LINE) if on else 0)
        self.text.tag_configure("pad_bottom", spacing3=int(h * (1 - READ_LINE)) if on else 0)

    # ---------------------------------------------------------------- reading focus
    def on_scroll(self, *_args):
        self.update_focus()

    def line_text(self, n):
        return self.text.get(f"{n}.0", f"{n}.end")

    def has_speech(self, n):
        """Line n is a [cue] and the speech that goes with it starts on the very next line."""
        if n < 1 or not is_cue(self.line_text(n)):
            return False
        nxt = self.line_text(n + 1)
        return bool(nxt.strip()) and not is_cue(nxt) and not is_heading(nxt)

    def skip_line(self, n):
        """Lines you never stop on: empty ones, and cues (they light up together with their speech)."""
        return not self.line_text(n).strip() or self.has_speech(n)

    def reading_line(self):
        """Index of the first line to read at/after the reading line."""
        y = int(self.text.winfo_height() * READ_LINE)
        n = int(self.text.index(f"@1,{y}").split(".")[0])
        last = int(self.text.index("end-1c").split(".")[0])
        m = n
        while m <= last and self.skip_line(m):
            m += 1
        return m if m <= last else n

    def update_focus(self):
        for tag in ("focus", "focus_bg", "cue_on"):
            self.text.tag_remove(tag, "1.0", "end")
        if not (self.locked and self.s.get("focus", True)):
            return
        n = self.reading_line()
        for i in ([n - 1, n] if self.has_speech(n - 1) else [n]):
            tag = "cue_on" if is_cue(self.line_text(i)) else "focus"
            self.text.tag_add(tag, f"{i}.0", f"{i}.0 lineend +1c")
            if i != 1:  # line 1 carries the big top padding; a band there would be a huge box
                self.text.tag_add("focus_bg", f"{i}.0", f"{i}.0 lineend +1c")

    def step_paragraph(self, direction):
        """Move the next/previous paragraph onto the reading line.

        A paragraph taller than the window is walked through one line at a time first,
        so nothing gets skipped in a small window (like the follow strip)."""
        n = self.reading_line()
        line = self.body_font.metrics("linespace") + 4
        read_y = int(self.text.winfo_height() * READ_LINE)
        if direction > 0:
            end = self.text.bbox(f"{n}.end")
            if end is None or end[1] + end[3] > self.text.winfo_height():  # rest of it is below
                self.scroll_px(line)
                return
        else:
            start = self.text.bbox(f"{n}.0")
            if start is None:
                self.scroll_px(-line)
                return
            if start[1] < read_y - line // 2:
                self.scroll_px(-min(line, read_y - start[1] - 2))
                return
        last = int(self.text.index("end-1c").split(".")[0])
        m = n + direction
        while 1 <= m <= last and self.skip_line(m):
            m += direction
        if not 1 <= m <= last:
            return
        self.move_line_to_reading_spot(m)

    def reading_index(self):
        """Start of the display line sitting on the reading line (keeps your place on resize)."""
        idx = self.text.index(f"@1,{int(self.text.winfo_height() * READ_LINE)} display linestart")
        if not self.text.get(f"{idx} linestart", f"{idx} lineend").strip():
            return f"{self.reading_line()}.0"
        n = int(idx.split(".")[0])
        return f"{n + 1}.0" if self.has_speech(n) else idx

    def move_line_to_reading_spot(self, m):
        idx = m if isinstance(m, str) else f"{m}.0"
        if self.text.bbox(idx) is None:
            self.text.see(idx)
            self.text.update_idletasks()
        box = self.text.bbox(idx)  # the first character's box, i.e. where the text starts
        if box:
            h = self.text.winfo_height()
            want = int(h * READ_LINE)
            n, col = idx.split(".")
            if col == "0" and self.has_speech(int(n) - 1):
                # sit a bit lower when that's needed to keep the whole cue above it in view
                tall = self.text.count(f"{int(n) - 1}.0", idx, "update", "ypixels")
                tall = tall[0] if isinstance(tall, tuple) else tall or 0
                want = max(want, min(tall + 2, int(h * 0.55)))
            self.scroll_px(box[1] - want + 2)

    def jump_section(self, direction):
        cur = self.reading_line() if self.locked else int(self.text.index("@1,1").split(".")[0])
        ranges = self.text.tag_ranges("heading")
        heads = sorted({int(str(ranges[i]).split(".")[0]) for i in range(0, len(ranges), 2)})
        target = next((h for h in heads if h > cur), None) if direction > 0 else \
            next((h for h in reversed(heads) if h < cur), None)
        if target is None:
            self.flash("No more sections that way." if heads else
                       "No sections found. Start a line with # (or 'Problem 1', 'Soal 1', ...) to make one.")
            return
        if self.locked:
            self.move_line_to_reading_spot(target)
        else:
            self.text.yview(f"{target}.0")

    def toggle_focus(self):
        self.s["focus"] = not self.s.get("focus", True)
        self.apply_read_look()
        self.flash("Reading focus " + ("on" if self.s["focus"] else "off"))
        self.save_settings_soon()

    def snap_near_camera(self):
        """Toggle: move under the webcam, or go back to where the window was before."""
        self.stop_follow()
        prev = self.s.get("restore_geometry")
        if prev:
            self.s["restore_geometry"] = None
            self.root.geometry(prev)
            self.camera_btn.configure(text="Near camera")
            self.flash("Back to where it was.  (Ctrl+Alt+C to snap under the camera again)")
        else:
            self.s["restore_geometry"] = self.root.geometry()
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            w, h = int(sw * 0.42), int(sh * 0.34)
            self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+0")
            self.camera_btn.configure(text="Restore")
            self.flash("Under the webcam, so you look at the lens.  (Ctrl+Alt+C to restore)")
        self.root.update_idletasks()
        self.update_padding()
        self.apply_window_styles()
        self.save_settings_soon()

    # ---------------------------------------------------------------- follow the pointer
    def toggle_follow(self):
        if self.following:
            self.stop_follow()
            self.flash("Follow off, window is back where it was.  (Ctrl+Alt+T to follow again)")
        else:
            self.start_follow()

    def start_follow(self):
        """Read mode as a narrow column that glides along right beside the mouse pointer.

        Point at the part of the scanned page you're explaining and the next words of the
        script sit right there, so your eyes stay on the document instead of on a side window."""
        if not self.locked:
            self.toggle_lock()
        self.following = True
        self.follow_restore = self.root.geometry()
        here = self.reading_index()
        self.status.pack_forget()
        self.fit_follow()
        self.move_line_to_reading_spot(here)
        self._anchor = self._pos = None
        self.follow_tick()

    def fit_follow(self):
        """A narrow column, a bit taller than wide: short lines (your eyes barely move
        sideways) and several lines of look-ahead."""
        sw = self.root.winfo_screenwidth()
        w = min(480, max(320, int(sw * FOLLOW_WIDTH)))
        h = int(w * FOLLOW_TALL)
        self.root.minsize(200, 60)
        self.root.geometry(f"{w}x{h}")
        self.root.update_idletasks()
        self.update_padding()
        # distance from the window's top edge (title bar included) to the middle of the
        # line being read, so that line can sit level with the pointer
        r = wt.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        self._read_off = (self.text.winfo_rooty() - r.top + int(self.text.winfo_height() * READ_LINE)
                          + self.body_font.metrics("linespace") // 2)

    def stop_follow(self):
        if not self.following:
            return
        self.following = False
        here = self.reading_index()
        self.root.minsize(280, 200)
        self.status.pack(side="bottom", fill="x", before=self.text)
        if self.follow_restore:
            self.root.geometry(self.follow_restore)
        self.follow_restore = None
        self.root.update_idletasks()
        self.update_padding()
        if self.locked:
            self.move_line_to_reading_spot(here)
        self.apply_window_styles()

    def follow_tick(self):
        if not self.following:
            return
        self.root.after(15, self.follow_tick)
        if self.hidden:
            return
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        r = wt.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        # only re-aim when the pointer leaves a small box, so circling an equation
        # while you talk doesn't make the text wobble
        a = self._anchor
        if a is None or abs(pt.x - a[0]) > FOLLOW_DEAD_X or abs(pt.y - a[1]) > FOLLOW_DEAD_Y:
            self._anchor = a = (pt.x, pt.y)
        ax, ay = a
        mon = work_area(ax, ay)
        # beside the pointer (right side, or left when there's no room), with the line
        # you're reading level with the pointer
        tx, ty = ax + FOLLOW_GAP, ay - self._read_off
        if tx + w > mon.right:
            tx = ax - FOLLOW_GAP - w
        tx = max(mon.left, min(tx, mon.right - w))
        ty = max(mon.top, min(ty, mon.bottom - h))
        if self._pos is None:
            x, y = tx, ty  # first frame: jump straight there
        else:
            x, y = self._pos
            x += (tx - x) * 0.22  # glide, don't jump
            y += (ty - y) * 0.22
            if abs(tx - x) < 1 and abs(ty - y) < 1:
                x, y = tx, ty
        self._pos = (x, y)
        ix, iy = int(round(x)), int(round(y))
        if (ix, iy) != (r.left, r.top):
            user32.SetWindowPos(self.hwnd, None, ix, iy, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def toggle_hide(self):
        self.hidden = not self.hidden
        self.hk.wheel_active = self.locked and not self.hidden
        if self.hidden:
            self.root.withdraw()
        else:
            self.root.deiconify()
            self.root.update_idletasks()
            self.apply_window_styles()

    # ---------------------------------------------------------------- scrolling
    def scroll_px(self, px):
        self.text.yview_scroll(int(px), "pixels")

    def play_toggle(self):
        self.playing = not self.playing
        self.last_tick = None
        if self.playing:
            self.root.after(16, self.tick)
        self.update_status()

    def tick(self):
        if not self.playing:
            return
        now = self.root.tk.call("clock", "milliseconds")
        if self.last_tick is not None:
            self._scroll_acc += self.s["speed"] * (now - self.last_tick) / 1000.0
            whole = int(self._scroll_acc)
            if whole:
                self._scroll_acc -= whole
                self.scroll_px(whole)
        self.last_tick = now
        if self.text.yview()[1] >= 1.0:
            self.playing = False
            self.update_status()
            return
        self.root.after(16, self.tick)

    # ---------------------------------------------------------------- hotkeys
    def poll_hotkeys(self):
        try:
            while True:
                self.handle(self.q.get_nowait())
        except queue.Empty:
            pass
        self.root.after(15, self.poll_hotkeys)

    def handle(self, action):
        line = self.body_font.metrics("linespace") + 14
        page = max(self.text.winfo_height() - line * 2, line)
        if isinstance(action, tuple) and action[0] == "wheel":
            # 120 = one wheel notch -> scroll about one line; touchpads send smaller steps
            self.scroll_px(-action[1] * line / 120)
            return
        if action == "lock":
            self.toggle_lock()
        elif action == "down":
            if self.locked and self.s.get("focus", True):
                self.step_paragraph(+1)
            else:
                self.scroll_px(line)
        elif action == "up":
            if self.locked and self.s.get("focus", True):
                self.step_paragraph(-1)
            else:
                self.scroll_px(-line)
        elif action == "next_section":
            self.jump_section(+1)
        elif action == "prev_section":
            self.jump_section(-1)
        elif action == "focus":
            self.toggle_focus()
        elif action == "camera":
            self.snap_near_camera()
        elif action == "follow":
            self.toggle_follow()
        elif action == "page_down":
            self.scroll_px(page)
        elif action == "page_up":
            self.scroll_px(-page)
        elif action == "top":
            self.text.yview_moveto(0)
        elif action == "play":
            self.play_toggle()
        elif action == "faster":
            self.s["speed"] = min(400, self.s["speed"] + 5)
            self.update_status()
        elif action == "slower":
            self.s["speed"] = max(5, self.s["speed"] - 5)
            self.update_status()
        elif action == "font_up":
            self.change_font(+2)
        elif action == "font_down":
            self.change_font(-2)
        elif action == "alpha_up":
            self.change_alpha(+0.05)
        elif action == "alpha_down":
            self.change_alpha(-0.05)
        elif action == "hide":
            self.toggle_hide()
        elif action == "quit":
            self.quit()

    # ---------------------------------------------------------------- appearance
    def cue_size(self):
        return max(8, round(self.s["font_size"] * 0.8))

    def change_font(self, delta):
        top = self.text.yview()[0]
        size = max(8, min(72, self.s["font_size"] + delta))
        self.s["font_size"] = size
        self.body_font.configure(size=size)
        self.bold_font.configure(size=size)
        self.head_font.configure(size=int(size * 1.25))
        self.cue_font.configure(size=self.cue_size())
        self.cue_bold_font.configure(size=self.cue_size())
        if self.following:
            self.fit_follow()
        self.text.yview_moveto(top)
        self.update_status()
        self.save_settings_soon()

    def change_alpha(self, delta):
        self.s["alpha"] = round(max(0.3, min(1.0, self.s["alpha"] + delta)), 2)
        self.root.attributes("-alpha", self.s["alpha"])
        self.apply_window_styles()
        self.update_status()
        self.save_settings_soon()

    def highlight(self):
        for tag in ("heading", "cue", "bold", "cue_bold", "mdmark", "pad_top", "pad_bottom"):
            self.text.tag_remove(tag, "1.0", "end")
        last = int(self.text.index("end-1c").split(".")[0])
        for i in range(1, last + 1):
            line = self.text.get(f"{i}.0", f"{i}.end")
            if is_heading(line):
                self.text.tag_add("heading", f"{i}.0", f"{i}.end")
                m = re.match(r"\s*#+\s*", line)
                if m:  # hide the "## " in READ mode
                    self.text.tag_add("mdmark", f"{i}.0", f"{i}.{m.end()}")
            cue = is_cue(line)
            if cue:
                self.text.tag_add("cue", f"{i}.0", f"{i}.0 lineend +1c")
            for m in re.finditer(r"\*\*(.+?)\*\*|__(.+?)__", line):
                self.text.tag_add("mdmark", f"{i}.{m.start()}", f"{i}.{m.start() + 2}")
                self.text.tag_add("cue_bold" if cue else "bold", f"{i}.{m.start() + 2}", f"{i}.{m.end() - 2}")
                self.text.tag_add("mdmark", f"{i}.{m.end() - 2}", f"{i}.{m.end()}")
        self.text.tag_add("pad_top", "1.0", "1.0 lineend +1c")
        self.text.tag_add("pad_bottom", "end-1c linestart", "end")
        self.update_focus()

    def update_status(self):
        if self._status_job:
            return  # a temporary message is showing
        mode = "READ" if self.locked else "EDIT"
        play = f"▶ {self.s['speed']}" if self.playing else "⏸"
        self.status.configure(
            text=f"{mode} · {self.capture_state()} · auto {play}   |   Ctrl+Alt + "
                 f"L {'edit' if self.locked else 'read'} · ↑↓ line · N/B problem · T follow · C camera · H hide",
            fg=("#E5C07B" if CAPTURABLE else DIM))

    def flash(self, msg, ms=2500):
        if self._status_job:
            self.root.after_cancel(self._status_job)
        self.status.configure(text=msg, fg="#E5C07B")

        def done():
            self._status_job = None
            self.update_status()
        self._status_job = self.root.after(ms, done)

    # ---------------------------------------------------------------- content
    def open_file(self):
        if self.locked:
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="Open script",
            filetypes=[("Text / Markdown", "*.txt *.md *.markdown"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                self.set_text(tidy(f.read()))
        except Exception as e:
            self.flash(f"Couldn't open file: {e}", 5000)
        self.apply_window_styles()  # file dialog can bump styles; re-hide immediately

    def clipboard_script(self):
        """The clipboard, tidied. A copied show/say table keeps its rows; anything else is plain text."""
        return tidy(html_to_script(clipboard_html()) or self.root.clipboard_get())

    def paste_replace(self):
        try:
            self.set_text(self.clipboard_script())
        except tk.TclError:
            self.flash("Clipboard is empty or not text.")

    def on_paste(self, _e=None):
        """Ctrl+V inside the script: insert the clipboard already tidied."""
        try:
            clip = self.clipboard_script()
        except tk.TclError:
            return "break"
        try:
            self.text.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.text.insert("insert", clip)
        self.text.see("insert")
        self.highlight()
        return "break"

    def tidy_current(self):
        top = self.text.yview()[0]
        self.text.edit_separator()
        new = tidy(self.text.get("1.0", "end-1c"))
        self.text.delete("1.0", "end")
        self.text.insert("1.0", new)
        self.text.edit_separator()
        self.text.yview_moveto(top)
        self.highlight()
        self.flash("Tidied. Ctrl+Z to undo.")

    def clear(self):
        self.set_text("")

    def set_text(self, content):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.yview_moveto(0)
        self.highlight()
        self.save_now()

    def on_modified(self, _e=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(700, self.save_now)

    def save_now(self):
        self._save_job = None
        self.highlight()
        try:
            with open(SCRIPT_FILE, "w", encoding="utf-8") as f:
                f.write(self.text.get("1.0", "end-1c"))
        except Exception:
            pass
        self.save_settings()

    def save_settings_soon(self):
        self.root.after(500, self.save_settings)

    def save_settings(self):
        try:
            if self.following and self.follow_restore:
                self.s["geometry"] = self.follow_restore  # next start: the normal window, not the strip
            elif not self.hidden:
                self.s["geometry"] = self.root.geometry()
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.s, f, indent=2)
        except Exception:
            pass

    def quit(self):
        self.save_now()
        self.hk.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Prompter().run()
