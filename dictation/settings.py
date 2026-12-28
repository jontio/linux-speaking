"""Which voice commands and punctuation words are switched on.

The tray's Settings window edits this. It is saved as JSON and read by the engine.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass

from . import actions, config, models, opinions, training

PATH = config.SETTINGS_FILE


@dataclass(frozen=True)
class Item:
    key: str            # a command name, or "say:<word>" for punctuation
    label: str          # its line in Settings: for a command, what you say, in quotes
    group: str
    default: bool = True
    phrases: tuple = ()  # for punctuation: the spoken phrases this switches


ITEMS = (
    Item("speech_only", "Ignore sounds that aren't speech", "Hearing"),
    Item("aloud", "Ignore whispering", "Hearing", default=False),
    Item("quick_listening", "Quicker recognition with Whisper models", "Speed", default=False),
    Item("hear_again", "Recheck split sentences", "Speed"),
    Item("left_context", "Use the previous phrase as context", "Speed"),
    Item("second_opinions", "Second opinions from other models  (experimental, slower)", "Speed", default=False),
    Item("short_wake", "\"Wake\", \"sleep\"", "Waking and sleeping", default=False),
    Item("noise", "\"That was a noise\"", "Hearing", default=False),
    Item("scratch", "\"Scratch that\"", "Editing"),
    Item("undo", "\"Undo that\"", "Editing"),
    Item("redo", "\"Redo that\"", "Editing"),
    Item("delete", "\"Delete that\"", "Editing"),
    Item("delete_words", "\"Delete last word\"  (or \"delete last 3 words\")", "Editing"),
    Item("spell", "\"Spell that\"", "Editing"),
    Item("tab", "\"Tab\"", "Editing"),
    Item("space", "\"Space\"  (or \"space 3\")", "Editing"),
    Item("backspace", "\"Backspace\"  (or \"backspace 3\")", "Editing"),
    Item("new_paragraph", "\"New paragraph\"", "Line breaks", phrases=("new paragraph",)),
    Item("new_line", "\"New line\"", "Line breaks", phrases=("new line",)),
    Item("press_enter", "\"Press enter\"", "Line breaks"),
    Item("enter", "\"Enter\"  (on its own)", "Line breaks",
         default=False),
    Item("line_end", "\"Go to end of line\"", "Moving the cursor"),
    Item("line_start", "\"Go to start of line\"", "Moving the cursor"),
    Item("word_left", "\"Move left 3 words\"  (or \"move back a word\")", "Moving the cursor"),
    Item("word_right", "\"Move right 3 words\"  (or \"move forward a word\")", "Moving the cursor"),
    Item("para_end", "\"Go to end of paragraph\"", "Moving the cursor"),
    Item("para_start", "\"Go to start of paragraph\"", "Moving the cursor"),
    Item("doc_top", "\"Go to top\"", "Moving the cursor"),
    Item("doc_end", "\"Go to bottom\"", "Moving the cursor"),
    Item("line_up", "\"Up 3 lines\"  (or \"up one line\")", "Lines"),
    Item("line_down", "\"Down 3 lines\"  (or \"down one line\")", "Lines"),
    Item("go_to_line", "\"Go to line 42\"  (VS Code, Kate, Word)", "Lines"),
    Item("select_line", "\"Select line\"", "Lines"),
    Item("delete_line", "\"Delete line\"  (or \"delete 3 lines\")", "Lines"),
    Item("duplicate_line", "\"Duplicate line\"  (VS Code)", "Lines"),
    Item("indent", "\"Indent\"  (VS Code, Word)", "Lines"),
    Item("outdent", "\"Outdent\"  (VS Code, Word)", "Lines"),
    Item("comment_line", "\"Comment line\", \"uncomment line\"  (VS Code)", "Lines"),
    Item("select", "\"Select\" and the words  (\"select the black cat\")", "Selecting"),
    Item("correct", "\"Correct\" and the words  (\"correct the black cat\")", "Selecting"),
    Item("choose_numbers", "Show numbers when several places match",
         "Selecting"),
    Item("select_all", "\"Select all\"", "Selecting"),
    Item("select_last", "\"Select that\"  (or \"correct that\")", "Selecting"),
    Item("unselect", "\"Unselect that\"", "Selecting"),
    Item("cap", "\"Cap that\"", "Formatting"),
    Item("all_caps", "\"All caps that\"", "Formatting"),
    Item("no_caps", "\"No caps that\"", "Formatting"),
    Item("bold", "\"Bold that\"", "Formatting"),
    Item("italic", "\"Italicize that\"", "Formatting"),
    Item("underline", "\"Underline that\"", "Formatting"),
    Item("keep_final", "Keep the full stop or question mark the recogniser writes at the end "
         "of a phrase", "Formatting", default=False),
    Item("tidy", "Correct earlier words from context", "Formatting"),
    Item("money", "Write money as figures  ($150)", "Formatting"),
    Item("other_apps", "Dictate into other programs' text boxes", "Other programs", default=False),
    # The whole of it is shown: what it says in brackets would be moved to its help, and
    # "Click OK" by itself read as one command, not as "click" and whatever is there.
    Item("click", "\"Click\" and the words on a button, link or menu",
         "Other programs", default=False),
    Item("vscode_cpp", "C and C++ commands in VS Code",
         "Programming"),
    Item("app", "\"What can I say\", \"open dictation settings\", \"show microphone level\", "
         "\"close that window\"", "This program's windows"),
    Item("commands_only", "Commands only  (nothing is typed)", "My shortcuts and commands", default=False),
    Item("run_programs", "Let my commands run programs", "My shortcuts and commands", default=False),
    Item("no_greeting_comma", "No comma after Hello or Hi  (\"Hello Bob\")", "Punctuation"),
    Item("say:full stop", "\"Full stop\"  .", "Punctuation", phrases=("full stop",)),
    Item("say:period", "\"Period\"  .", "Punctuation", default=False, phrases=("period",)),
    Item("say:comma", "\"Comma\"  ,", "Punctuation", phrases=("comma",)),
    Item("say:question mark", "\"Question mark\"  ?", "Punctuation", phrases=("question mark",)),
    Item("say:exclamation mark", "\"Exclamation mark\" / \"exclamation point\"  !", "Punctuation",
         phrases=("exclamation mark", "exclamation point")),
    Item("say:colon", "\"Colon\"  :", "Punctuation", phrases=("colon",)),
    Item("say:semicolon", "\"Semicolon\"  ;", "Punctuation", phrases=("semicolon", "semi colon")),
    Item("say:hyphen", "\"Hyphen\"  -", "Punctuation", phrases=("hyphen",)),
    Item("say:ellipsis", "\"Ellipsis\"  …", "Punctuation", phrases=("ellipsis",)),
    Item("say:brackets", "\"Open bracket\" / \"close bracket\", or \"open paren\" / "
         "\"close paren\"  ( )", "Punctuation",
         phrases=("open bracket", "close bracket", "open paren", "close paren",
                  "open parenthesis", "close parenthesis")),
    Item("say:quotes", "\"Open quote\" / \"close quote\"  “ ”", "Punctuation",
         phrases=("open quote", "close quote")),
    Item("say:quote", "\"Quote\" / \"unquote\"  “ ”", "Punctuation", default=False,
         phrases=("quote", "unquote", "end quote")),
    Item("say:single quotes", "\"Open single quote\" / \"close single quote\"  ‘ ’",
         "Punctuation", phrases=("open single quote", "close single quote")),
    Item("say:square brackets", "\"Open square bracket\" / \"close square bracket\"  [ ]",
         "Punctuation", phrases=("open square bracket", "close square bracket")),
    Item("say:curly brackets", "\"Open curly bracket\" / \"close curly bracket\", or \"open "
         "brace\" / \"close brace\"  { }", "Punctuation",
         phrases=("open curly bracket", "close curly bracket", "open brace", "close brace")),
    Item("say:dash", "\"Dash\"  –", "Punctuation", default=False, phrases=("dash",)),
    Item("say:em dash", "\"Em dash\" / \"en dash\"  — –", "Punctuation",
         phrases=("em dash", "en dash")),
    Item("say:slash", "\"Slash\"  /", "Punctuation", default=False, phrases=("slash",)),
    Item("say:forward slash", "\"Forward slash\" / \"backslash\"  / \\", "Punctuation",
         phrases=("forward slash", "backslash", "back slash")),
    Item("say:apostrophe", "\"Apostrophe\"  '", "Punctuation", phrases=("apostrophe",)),
    Item("say:at sign", "\"At sign\"  @", "Punctuation", phrases=("at sign",)),
    Item("say:ampersand", "\"Ampersand\"  &", "Punctuation", phrases=("ampersand",)),
    Item("say:percent sign", "\"Percent sign\"  %", "Punctuation", phrases=("percent sign",)),
    Item("say:hash sign", "\"Hash sign\" / \"number sign\"  #", "Punctuation",
         phrases=("hash sign", "number sign")),
    Item("say:dollar sign", "\"Dollar sign\" / \"euro sign\"  $ €", "Punctuation",
         phrases=("dollar sign", "euro sign")),
)
BY_KEY = {item.key: item for item in ITEMS}

# More about each one than its line has room for: shown when the mouse rests on it.
HELP = {
    "speech_only": "Drops rustles and clicks that a Parakeet model would write as words.",
    "aloud": "Only types what you say aloud, not what you whisper. A very short word may now and "
             "then be missed.",
    "noise": "Say it after a stray sound is typed as words. The words are removed, and the sound "
             "is saved on this computer.",
    "quick_listening": "Gives Whisper only as much sound as it needs. Now and then a phrase has "
                       "to be done twice.",
    "second_opinions": "A second model also hears each phrase, and a third settles it if they "
                       "differ.",
    "short_wake": "Say just \"wake\" or \"sleep\". \"Wake up\" and \"go to sleep\" always work.",
    "scratch": "Removes the last phrase you dictated. Say it again to remove the one before.",
    "undo": "The program's own Undo.",
    "redo": "The program's own Redo.",
    "delete": "Deletes the selection, or the last phrase if nothing is selected.",
    "delete_words": "Deletes one or more words before the cursor.",
    "spell": "Opens a box to spell a word letter by letter. Say \"done\" to type it, or "
             "\"cancel\".",
    "tab": "Presses Tab, to indent or move to the next box.",
    "space": "Types one or more spaces.",
    "backspace": "Deletes the character before the cursor, or the selection.",
    "new_paragraph": "Starts a new paragraph. In plain text, leaves a blank line.",
    "new_line": "Starts a new line. In a chat box, this doesn't send the message.",
    "press_enter": "Presses Enter. In a chat box, this sends the message.",
    "enter": "Presses Enter. Off by default, because the word comes up in ordinary speech.",
    "line_end": "Moves the cursor to the end of the line. \"Move to\" and \"jump to\" also work.",
    "line_start": "Moves the cursor to the start of the line.",
    "word_left": "Moves the cursor back by one or more words.",
    "word_right": "Moves the cursor forward by one or more words.",
    "para_end": "Moves to the end of the paragraph. Say it again for the next one.",
    "para_start": "Moves to the start of the paragraph. Say it again for the one before.",
    "doc_top": "Moves to the start of the document.",
    "doc_end": "Moves to the end of the document.",
    "line_up": "Moves the cursor up by one or more lines.",
    "line_down": "Moves the cursor down by one or more lines.",
    "go_to_line": "Jumps to a line by its number.",
    "select_line": "Selects the current line.",
    "delete_line": "Deletes the current line, or several from there down.",
    "duplicate_line": "Copies the current line below itself.",
    "indent": "Indents the current line or the selected lines.",
    "outdent": "Moves the current line or the selected lines back one step.",
    "comment_line": "Turns the line into a comment, or back into code.",
    "select": "Selects matching words near the cursor. What you say next replaces them.",
    "correct": "Selects the words, replaces them with what you say next, then puts the cursor "
               "back where it was.",
    "choose_numbers": "Say the number of the one you mean. Unticked, the nearest is used.",
    "select_all": "Selects the whole document or text box.",
    "select_last": "Selects the last phrase you dictated.",
    "unselect": "Clears the selection without changing the text.",
    "cap": "Capitalises each word of the selection or last phrase.",
    "all_caps": "Puts the selection or last phrase in capitals.",
    "no_caps": "Puts the selection or last phrase in lower case.",
    "bold": "Makes the selection or last phrase bold. Not in plain text.",
    "italic": "Makes the selection or last phrase italic. Not in plain text.",
    "underline": "Underlines the selection or last phrase, in Writer, Word, Outlook and "
                 "Thunderbird.",
    "other_apps": "Types into whichever text box has the keyboard, in any program. Never into "
                  "password boxes.",
    "vscode_cpp": "Types what you say as code in C and C++ files. Unticked, they are treated as "
                  "plain text.",
    "keep_final": "Keeps the full stop or question mark written at the end of each phrase.",
    "money": "Types \"a hundred and fifty dollars\" as $150.",
    "commands_only": "Only commands work, and nothing else you say is typed. The tray icon shows "
                     "a C while this is on.",
    "run_programs": "Allows lines with \"run:\" to start programs. Their commands need two or "
                    "more words.",
    "click": "Presses the button, link or menu with that name in the window in front. Not every "
             "program supports it.",
    "app": "Opens or closes this program's own windows.",
    "no_greeting_comma": "Types \"Hello Bob\" instead of \"Hello, Bob\".",
    "left_context": "Better words and full stops with Parakeet models. Each phrase takes "
                    "slightly longer.",
    "hear_again": "If you pause in the middle of a sentence, both halves are checked again "
                  "together.",
    "tidy": "Uses your next words to fix a wrong word or full stop just typed. Downloads a 138 "
            "MB model once.",
}


def help_for(key: str) -> str:
    """What a tick box is for, at more length than its line: for the mouse resting on it."""
    if key in HELP:
        return HELP[key]
    if key.startswith("say:"):
        return ("Types the sign. Unticked, the words are typed instead.")
    return ""
# Settings that aren't commands: they are asked about by name, not left out of what is heard.
OPTIONS = frozenset({"choose_numbers", "vscode_cpp", "other_apps", "keep_final", "money",
                     "quick_listening", "second_opinions", "no_greeting_comma", "tidy", "hear_again", "left_context",
                     "speech_only", "aloud", "run_programs", "commands_only"})
WINDOWS_ONLY = frozenset()  # tick boxes shown on Windows only: none now

MOST_SHORTCUTS, LONGEST_SHORTCUT = 200, 2000


def parse_shortcuts(text: str) -> tuple:
    """The person's own shortcuts and commands as typed into Settings, one to a line,
    "what is said = what is typed", or "= keys: ...", "= open: ...", "= run: ..." for a
    command that does something (see actions.py): ({said: what is written after the
    sign}, [the lines that couldn't be understood, and why]).

    A line that starts with a space carries on the text of the one above, as a new line
    of it: an address is written as it will be typed. Nothing needs escaping, so a
    backslash is a backslash. A line that is empty or starts with # is passed over."""
    found, problems, last = {}, [], None
    for line in text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line[:1] in " \t":
            if last is None:
                problems.append(_shortened(line.strip()))
            elif len(found[last]) + len(line.strip()) < LONGEST_SHORTCUT:
                found[last] += "\n" + line.strip()
            continue
        said, sign, typed = line.partition("=")
        said = " ".join(said.lower().split())
        typed, last = typed.strip(), None
        if not sign or not said or not typed or len(typed) > LONGEST_SHORTCUT:
            problems.append(_shortened(line.strip()))
        elif len(found) >= MOST_SHORTCUTS and said not in found:
            problems.append(f"{said}  (only {MOST_SHORTCUTS} are kept)")
        else:
            found[said] = typed
            last = said
    # A command of the person's own, which does something and types nothing (see
    # actions.py), has to be one that can be done: or it is left out, and said why.
    for said, written in list(found.items()):
        wrong = actions.problem(said, written)
        if wrong:
            del found[said]
            problems.append(f"{said}  ({wrong})")
    return found, problems


def _shortened(line: str) -> str:
    return line if len(line) <= 60 else line[:57] + "..."


def _remote(saved) -> dict:
    """The other computer that does the listening, with anything missing filled in."""
    saved = saved if isinstance(saved, dict) else {}
    sound = saved.get("sound")
    return {"on": bool(saved.get("on", False)), "address": str(saved.get("address", "")).strip(),
            "key": str(saved.get("key", "")).strip(), "model": str(saved.get("model", "")),
            "wake": bool(saved.get("wake", False)),
            # How the sound is packed for the journey: see config.SOUNDS.
            "sound": sound if sound in config.SOUNDS else config.SOUNDS[0]}


def _share(saved) -> dict:
    """Whether other computers may use this one's recogniser, the key they need, and
    which network they can reach it over: the name of one of this computer's networks
    (see remote.networks), or "" for every network it is on."""
    saved = saved if isinstance(saved, dict) else {}
    where = saved.get("where")
    return {"on": bool(saved.get("on", False)), "key": str(saved.get("key", "")).strip(),
            "where": where.strip() if isinstance(where, str) and len(where) <= 100 else ""}


# Where full stops go at the ends of phrases (see joins.py, which has the same three).
SENTENCE_ENDS = ("said", "words", "pause")

_saving = threading.Lock()  # one save at a time: the engine's worker saves, and so do the windows


class Settings:
    def __init__(self, states: dict | None = None, path: str | None = None, model: str = "",
                 microphone: str = "", words=(), remote=None, share=None, look: str = "",
                 hotkey: str = "", shortcuts=None, sentence_ends: str = ""):
        self.states = dict(states or {})
        self.path = path
        self.model = model  # the chosen speech model's folder name, or "" for the default
        self.microphone = microphone  # Windows: the recording device's name, or "" for the default
        self.look = look  # Windows: the look of the Settings window and the menu: see looks.py
        self.words = tuple(words)  # the person's own names and terms: see vocabulary.py
        # Another computer that does the listening, and letting others use this one: see
        # remote.py. Each is a dict; an empty one means it has never been set up.
        self.remote = _remote(remote)
        self.share = _share(share)
        self.hotkey = hotkey  # the key that switches dictation on and off, by its name: "" for none
        self.shortcuts = dict(shortcuts or {})  # what is said, in small letters -> the text it types
        # Where full stops go at the ends of phrases: "said", "words" or "pause" (see
        # joins.py). Settings from before there was a choice had a tick box for keeping the
        # recogniser's stop, which is "pause".
        if sentence_ends not in SENTENCE_ENDS:
            sentence_ends = "pause" if self.states.get("keep_final") else SENTENCE_ENDS[0]
        self.sentence_ends = sentence_ends
        self.first_time = False  # whether load() found no settings file at all

    @classmethod
    def load(cls, path: str = PATH) -> "Settings":
        # Looked at before anything is read. A file that is there, even one that can't be
        # read or made out, is not a first time.
        first_time = not os.path.exists(path)
        try:
            if os.name != "nt" and os.stat(path).st_mode & 0o077:
                os.chmod(path, 0o600)  # one saved before it was kept to its owner
        except OSError:
            pass
        try:
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            states, model = saved.get("states", {}), str(saved.get("model", ""))
            microphone = str(saved.get("microphone", ""))
            words = saved.get("words", [])
            words = [str(w) for w in words] if isinstance(words, list) else []
            remote, share = saved.get("remote"), saved.get("share")
            look = str(saved.get("look", ""))
            if not isinstance(states, dict):
                states = {}
            if "hotkey" in saved:
                hotkey = saved["hotkey"] if isinstance(saved["hotkey"], str) else ""
            else:
                # A file from before there was a choice of key. It had a tick box for the
                # + of the number pad, which was on unless the file says otherwise. (Read
                # here, from the states as they were saved: that tick box is no more.)
                hotkey = "Number pad +" if states.get("numpad_plus", True) else ""
            sentence_ends = saved.get("sentence_ends")
            sentence_ends = sentence_ends if isinstance(sentence_ends, str) else ""
            shortcuts = saved.get("shortcuts")
            shortcuts = {said: typed for said, typed in shortcuts.items()
                         if isinstance(said, str) and isinstance(typed, str)
                         } if isinstance(shortcuts, dict) else {}
        except (OSError, ValueError, AttributeError):
            states, model, microphone, words, remote, share, look = {}, "", "", [], None, None, ""
            hotkey, shortcuts, sentence_ends = "", {}, ""
        loaded = cls({k: bool(v) for k, v in states.items() if k in BY_KEY}, path, model,
                     microphone, words, remote, share, look, hotkey, shortcuts, sentence_ends)
        loaded.first_time = first_time
        return loaded

    def save(self) -> None:
        if not self.path:
            return
        with _saving:
            # Where the settings really are. If the file is a link to one kept somewhere
            # else (with the rest of a person's settings, say), it is that one that is
            # written, and the link stays a link.
            path = os.path.realpath(self.path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            # The key is written even when there is none: its being missing is how a
            # file from before there was a choice of key is known (see load).
            saved = {"states": dict(self.states), "model": self.model, "hotkey": self.hotkey,
                     "sentence_ends": self.sentence_ends}
            if self.microphone:
                saved["microphone"] = self.microphone
            if self.words:
                saved["words"] = list(self.words)
            if self.remote["address"] or self.remote["key"]:
                saved["remote"] = self.remote
            if self.share["key"]:
                saved["share"] = self.share
            if self.look:
                saved["look"] = self.look
            if self.shortcuts:
                saved["shortcuts"] = dict(self.shortcuts)
            # Written beside the file and then put in its place, so that a write cut short
            # (a full disk, the power going) leaves the old settings and not half of the
            # new. Only the person's own account may read it: it can hold the keys for
            # sharing. The file beside it has a name nobody else is using: another
            # program saving at the same moment has its own.
            new = f"{path}.{os.getpid()}.{threading.get_ident()}.new"
            try:
                with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                               encoding="utf-8") as f:
                    json.dump(saved, f, indent=1, sort_keys=True)
                    f.flush()
                    os.fsync(f.fileno())
                for attempt in range(20):
                    try:
                        os.replace(new, path)
                        break
                    except PermissionError:   # Windows: something has the old one open just now
                        if attempt == 19:
                            raise
                        time.sleep(0.05)
            except BaseException:
                try:
                    os.remove(new)        # nothing half written is left lying beside it
                except OSError:
                    pass
                raise

    def enabled(self, key: str) -> bool:
        return self.states.get(key, BY_KEY[key].default)

    def set(self, key: str, on: bool) -> None:
        self.states[key] = bool(on)
        self.save()

    def set_model(self, model: str) -> None:
        self.model = model
        self.save()

    def set_microphone(self, microphone: str) -> None:
        self.microphone = microphone
        self.save()

    def set_look(self, look: str) -> None:
        self.look = look
        self.save()

    def set_words(self, words) -> None:
        self.words = tuple(words)
        self.save()

    def set_hotkey(self, name: str) -> None:
        """The key that switches dictation on and off, by its name in hotkey.KEYS: "" for
        none. (Windows.)"""
        self.hotkey = str(name)
        self.save()

    def shortcuts_text(self) -> str:
        """The shortcuts as they are shown in Settings: see parse_shortcuts."""
        return "\n".join(f"{said} = " + typed.replace("\n", "\n    ")
                         for said, typed in getattr(self, "shortcuts", {}).items())

    def set_shortcuts(self, text: str) -> list:
        """Set the shortcuts from what was typed into Settings. The lines that couldn't be
        understood are handed back, for the window to show; the rest are kept."""
        found, problems = parse_shortcuts(text)
        if found != getattr(self, "shortcuts", {}):
            self.shortcuts = found
            self.save()
        return problems

    def set_sentence_ends(self, chosen: str) -> None:
        """Where full stops go at the ends of phrases: see joins.py. The old tick box is
        kept in step, for an earlier version reading the same file."""
        if chosen in SENTENCE_ENDS:
            self.sentence_ends = chosen
            self.states["keep_final"] = chosen == "pause"
            self.save()

    def set_remote(self, **changes) -> None:
        self.remote = _remote({**self.remote, **changes})
        self.save()

    def set_share(self, **changes) -> None:
        self.share = _share({**self.share, **changes})
        self.save()

    def wake_words(self) -> tuple:
        """What to say to wake it and to send it to sleep: the shortest that will do."""
        return ("wake", "sleep") if self.enabled("short_wake") else ("wake up", "go to sleep")

    def disabled_commands(self) -> frozenset:
        """Names of commands that are switched off."""
        return frozenset(
            i.key for i in ITEMS
            if not i.key.startswith("say:") and i.key not in OPTIONS and not self.enabled(i.key)
        )

    def spoken_off(self) -> list:
        """Spoken phrases that should be typed as ordinary words."""
        return sorted(p for i in ITEMS if not self.enabled(i.key) for p in i.phrases)


# ---- speech models -----------------------------------------------------------------
_SIZES = (  # (text in the folder name, order, description), most specific first
    ("distil_large", 7, "Distil large: almost as accurate as Large, faster"),
    ("distil-large", 7, "Distil large: almost as accurate as Large, faster"),
    ("distil_medium", 5, "Distil medium: faster than Medium"),
    ("distil-medium", 5, "Distil medium: faster than Medium"),
    ("distil_small", 3, "Distil small: about as fast as Small"),
    ("distil-small", 3, "Distil small: about as fast as Small"),
    ("parakeet-unified", 11, "Parakeet Unified: fast and accurate"),
    ("parakeet", 10, "Parakeet v2: fast and accurate"),
    ("turbo", 8, "Large turbo: faster than Large"),
    ("large", 9, "Large: the most accurate Whisper, very slow"),
    ("medium", 6, "Medium: accurate, slow"),
    ("small", 4, "Small: good on most computers"),
    ("base", 2, "Base: fast, less accurate"),
    ("tiny", 1, "Tiny: fastest, least accurate"),
)


# The model to suggest to somebody new: the fewest words wrong of those tried, and quick.
# (The installer fetches Small and Base, which is what "wake up" is listened for with.)
RECOMMENDED = "parakeet-unified-en-0.6b"


def model_label(name: str) -> tuple[int, str]:
    """An order and a plain description for a model folder name."""
    low = name.lower()
    if low == RECOMMENDED:
        return 11, f"Parakeet Unified: recommended  ({name})"
    for key, order, label in _SIZES:
        if key in low:
            extra = ", many languages" if "multilang" in low else ""
            extra += ", at full precision" if low.endswith("-full") else ""
            return order, f"{label}{extra}  ({name})"
    return 99, name


def available_models(model_dir: str) -> list:
    """(folder name, description) for each speech model in `model_dir`, smallest first."""
    try:
        names = [n for n in os.listdir(model_dir)
                 if models.kind(model_dir, n)
                 and not n.endswith(".part")]  # one still being fetched: see models.py
    except OSError:
        names = []
    # A model retrained here goes by the name it was given: see training.py.
    return [(n, training.label(model_dir, n) or model_label(n)[1])
            for n in sorted(names, key=lambda n: (model_label(n)[0], n))]


def wake_there(remote: dict, model_dir: str) -> tuple:
    """(whether the other computer listens for "wake up" as well, whether it has to).

    It has to where this computer has no speech model of its own: there is nothing here
    to hear "wake up" with. With a model here it is as it was chosen, which is not to,
    to begin with: then nothing is sent while dictation is asleep."""
    forced = not available_models(model_dir)
    return forced or bool(remote.get("wake")), forced


def without_effect(chosen: str, remote: dict, model_dir: str) -> dict:
    """{setting: why it would do nothing as things stand}, for Settings to grey those
    out. `chosen` is the model in use on this computer, `remote` the other computer that
    does the listening, if one is set up.

    Most settings are about what is done with the words, whichever model wrote them, and
    are never here. These few are about the listening itself."""
    def parakeet(name: str) -> bool:
        # By its name, too: a model on the other computer can't be looked at from here.
        return "parakeet" in name.lower() or models.kind(model_dir, name) == "transducer"

    there = remote.get("model", "") if remote.get("on") else ""
    found = {}
    if not parakeet(chosen) and not (there and parakeet(there)):
        found["speech_only"] = "Only used with Parakeet models."
    if not remote.get("on"):
        # With the listening done on another computer, the opinions are asked for there.
        wanted = opinions.others(chosen)
        missing = [name for name in wanted if not models.kind(model_dir, name)]
        if missing:
            found["second_opinions"] = (
                "Second opinions come from "
                + " and ".join(model_label(name)[1].split(":")[0] for name in wanted)
                + ". Not installed: " + ", ".join(missing)
                + ". Get them from \"Install or remove models\".")
    return found
