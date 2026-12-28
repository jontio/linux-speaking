"""Dictating into a panel of VS Code, such as an assistant's chat box: finding the box that
has the keyboard on Windows, and telling it from the file that is open beside it."""
import sys
import types
import unittest
from unittest import mock

from dictation import keys_target
from dictation.keys_target import KeysTarget, in_vscodes_file
from dictation.targets import PANEL, Targets

CLAUDE = ["messageInput_cKsPxg", "messageInputContainer_cKsPxg", "chatContainer_07S1Yg", "vscode-dark"]
FILE = ["inputarea monaco-mouse-cursor-text", "overflow-guard", "monaco-editor", "editor-instance",
        "editor-group-container active"]


class WhichBoxItIs(unittest.TestCase):
    def test_the_file(self):
        self.assertTrue(in_vscodes_file(FILE))
        self.assertTrue(in_vscodes_file(["native-edit-context"] + FILE[1:]))

    def test_the_terminal_counts_as_the_file(self):
        self.assertTrue(in_vscodes_file(["xterm-helper-textarea", "xterm-helpers", "terminal xterm"]))

    def test_the_boxes_beside_it(self):
        self.assertFalse(in_vscodes_file(CLAUDE))
        # VS Code's own chat box, and a commit's message, are the same kind of box as the file's.
        self.assertFalse(in_vscodes_file(["native-edit-context", "monaco-editor", "interactive-input-part"]))
        # The box for finding words is over the file, but it isn't the file.
        self.assertFalse(in_vscodes_file(["input", "find-widget", "editor-instance"]))
        self.assertFalse(in_vscodes_file([]))


class Element:
    def __init__(self, kind, classes=("",), text=False, focus=False, framework="Chrome"):
        self.CurrentControlType, self.classes, self.text = kind, list(classes), text
        self.CurrentHasKeyboardFocus, self.CurrentFrameworkId = focus, framework
        self.CurrentClassName, self.CurrentIsPassword = self.classes[0], False

    def GetCurrentPattern(self, _):
        return self.text


class Found(list):
    Length = property(len)
    GetElement = list.__getitem__


class Interface:
    """Windows' accessibility interface: gives `answers` in turn to "what has the keyboard?"
    (the last again and again), and `inside` to who looks for a box in the window."""

    def __init__(self, answers, inside=()):
        self.answers, self.inside, self.looked, self.asked = list(answers), inside, 0, 0
        self.RawViewWalker = self

    def GetFocusedElement(self):
        self.asked += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def GetParentElement(self, element):
        return Element(0, element.classes[1:]) if len(element.classes) > 1 else None

    def CreatePropertyCondition(self, *what):
        return what
    CreateOrCondition = CreateAndCondition = CreatePropertyCondition

    def ElementFromHandle(self, _):
        return self

    def FindAll(self, *_):
        self.looked += 1
        return Found(self.inside)


API = types.SimpleNamespace(
    UIA_TextPatternId=1, UIA_ControlTypePropertyId=2, UIA_HasKeyboardFocusPropertyId=3,
    UIA_EditControlTypeId=50004, UIA_ComboBoxControlTypeId=50003, TreeScope_Descendants=4)
FRAME = Element(50033)                                   # what VS Code gave for Claude's panel
MENU = Element(50011, focus=True)


class TheBoxWithTheKeyboard(unittest.TestCase):
    def setUp(self):
        self.box = Element(50004, CLAUDE, text=True, focus=True)
        self.window = 7
        fake = types.SimpleNamespace(in_front=lambda: self.window)
        for patch in (mock.patch.dict(sys.modules, {"dictation.winapi": fake}),
                      mock.patch.object(keys_target.time, "sleep")):
            started = patch.start()
            self.addCleanup(patch.stop)
        self.sleep = started

    def target(self, *answers, inside=()):
        target = KeysTarget(lambda: True, look=lambda: None)
        target._look, target._api, target._uia = None, API, Interface(answers, inside)
        return target

    def test_what_windows_says_is_taken_where_it_can_be_typed_into(self):
        target = self.target(self.box)
        self.assertIs(target._focused_box(), self.box)
        self.assertEqual((target._uia.looked, target._uia.asked), (0, 1))

    def test_the_box_is_found_inside_the_frame(self):
        target = self.target(FRAME, inside=[self.box])
        self.assertIs(target._focused_box(), self.box)
        self.assertIs(target._focused_box(), self.box)
        self.assertEqual(target._uia.looked, 1)          # it isn't looked for again
        self.window = 8
        target._focused_box()
        self.assertEqual(target._uia.looked, 2)          # but it is in another window
        self.sleep.assert_not_called()

    def test_a_program_that_takes_a_moment_to_answer_is_asked_again(self):
        for first in (FRAME, MENU):
            target = self.target(first, first, self.box)
            self.assertIs(target._focused_box(), self.box)

    def test_a_button_is_not_waited_for_every_time(self):
        target = self.target(MENU, inside=[self.box])
        self.assertIs(target._focused_box(), MENU)       # keys would go to the menu: nothing is typed
        self.assertEqual(target._uia.looked, 0)
        waits = self.sleep.call_count
        self.assertEqual(waits, len(keys_target.WAITS))
        target._focused_box()
        self.assertEqual(self.sleep.call_count, waits)

    def test_no_guess_is_made_between_two_boxes(self):
        target = self.target(FRAME, inside=[self.box, self.box])
        self.assertIs(target._focused_box(), FRAME)

    def test_other_programs_are_taken_at_their_word(self):
        notepad = Element(50033, framework="Win32")
        target = self.target(notepad, inside=[self.box])
        self.assertIs(target._focused_box(), notepad)
        self.assertEqual((target._uia.looked, self.sleep.call_count), (0, 0))

    def test_whether_it_is_a_panel(self):
        self.assertTrue(self.target(self.box)._panel())
        self.assertFalse(self.target(Element(50004, FILE, text=True, focus=True))._panel())
        self.assertFalse(self.target(MENU)._panel())
        secret = Element(50004, CLAUDE, text=True, focus=True)
        secret.CurrentIsPassword = True
        self.assertFalse(self.target(secret)._panel())


class Program:
    def __init__(self, name, ready=True, panel=False):
        self.name, self.ready, self.panel, self.asked = name, ready, panel, []

    def request(self, message, timeout=0):
        self.asked.append(message["op"])
        if message["op"] == "panel":
            return {"ok": True, "panel": self.panel}
        return {"ok": True, "ready": self.ready, "from": self.name}


class WhereTheWordsGo(unittest.TestCase):
    def sent_to(self, vscode, other):
        targets = Targets(vscode=vscode, other=other)
        with mock.patch("dictation.targets.client.request", return_value={"ok": False}):
            return targets.request({"op": "context"}).get("from"), targets

    def test_into_the_panel_with_a_file_open_beside_it(self):
        where, targets = self.sent_to(Program("VS Code"), Program("other", panel=True))
        self.assertEqual((where, targets.name), ("other", PANEL))
        self.assertTrue(targets.typed())                 # typed key by key, as any such box is

    def test_into_the_file_when_the_keyboard_is_there(self):
        where, targets = self.sent_to(Program("VS Code"), Program("other"))
        self.assertEqual((where, targets.name), ("VS Code", "VS Code"))

    def test_not_into_the_file_where_the_panel_cannot_be_typed_into(self):
        # Such as when the desktop hasn't allowed key presses: what was meant for the chat
        # must not turn up in the file.
        vscode = Program("VS Code")
        self.sent_to(vscode, Program("other", ready=False, panel=True))
        self.assertEqual(vscode.asked, ["status"])

    def test_into_the_file_where_there_is_nothing_to_tell_a_panel_by(self):
        self.assertEqual(self.sent_to(Program("VS Code"), None)[0], "VS Code")

    def test_with_the_setting_off_nothing_is_looked_for(self):
        target = KeysTarget(lambda: False, look=lambda: None)
        self.assertFalse(target.request({"op": "panel"}).get("panel"))

    def test_the_other_boxes_are_not_asked_about_panels_unless_vs_code_is_in_front(self):
        other = Program("other", panel=True)
        self.sent_to(Program("VS Code", ready=False), other)
        self.assertNotIn("panel", other.asked)


class Node:
    def __init__(self, classes):
        self.classes = list(classes)

    def get_attributes(self):
        return {"class": self.classes[0]}

    def get_parent(self):
        return Node(self.classes[1:]) if len(self.classes) > 1 else None


class OnLinux(unittest.TestCase):
    def target(self, found):
        from dictation.web_target import WebBoxTarget
        target = WebBoxTarget.__new__(WebBoxTarget)
        target._object, target._no_box_until, self.searches = None, 0.0, 0

        def focused():
            self.searches += 1
            return found
        target._focused = focused
        return target

    def test_the_chat_box_and_the_file(self):
        self.assertTrue(self.target(Node(CLAUDE))._panel())
        self.assertFalse(self.target(Node(FILE))._panel())

    def test_a_window_with_no_box_is_not_searched_with_every_request(self):
        target = self.target(None)
        self.assertFalse(target._panel())
        self.assertFalse(target._panel())
        self.assertEqual(self.searches, 1)


if __name__ == "__main__":
    unittest.main()
