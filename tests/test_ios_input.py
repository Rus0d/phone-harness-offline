"""Two fixes found on a real phone on 2026-12-10 (macOS 27, pyobjc 13).

- Vision OCR died with "NSInvalidArgumentException - key does not exist":
  an empty Python dict passed as Objective-C options is refused there.
- open_app typed the app name as key codes, which the iPhone read through its
  Ukrainian keyboard: "YouTube" became "нщгегиу".
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

try:
    import Quartz  # noqa: F401
    from phone_harness import ios, ocr
except ImportError:            # no pyobjc (not macOS)
    ios = ocr = None


def _png_with_text(path, text):
    """Draw `text` in black on white and write a PNG, with Quartz only."""
    import Quartz as Q
    from CoreText import CTLineCreateWithAttributedString, CTLineDraw
    from Foundation import NSAttributedString, NSURL
    from AppKit import NSFont, NSFontAttributeName

    w, h = 600, 160
    space = Q.CGColorSpaceCreateDeviceRGB()
    ctx = Q.CGBitmapContextCreate(None, w, h, 8, 4 * w, space,
                                  Q.kCGImageAlphaPremultipliedLast)
    Q.CGContextSetRGBFillColor(ctx, 1, 1, 1, 1)
    Q.CGContextFillRect(ctx, Q.CGRectMake(0, 0, w, h))
    attrs = {NSFontAttributeName: NSFont.systemFontOfSize_(48)}
    line = CTLineCreateWithAttributedString(
        NSAttributedString.alloc().initWithString_attributes_(text, attrs))
    Q.CGContextSetTextPosition(ctx, 30, 60)
    CTLineDraw(line, ctx)
    image = Q.CGBitmapContextCreateImage(ctx)
    dest = Q.CGImageDestinationCreateWithURL(NSURL.fileURLWithPath_(str(path)),
                                             "public.png", 1, None)
    Q.CGImageDestinationAddImage(dest, image, None)
    Q.CGImageDestinationFinalize(dest)


@unittest.skipIf(ocr is None, "needs macOS and pyobjc")
class VisionOcr(unittest.TestCase):
    def test_recognize_reads_latin_and_cyrillic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "text.png"
            _png_with_text(path, "YouTube Майкл")
            boxes = ocr.recognize(str(path), {"x": 0, "y": 0, "w": 600, "h": 160})
        text = " ".join(b["text"] for b in boxes)
        self.assertIn("YouTube", text)
        self.assertIn("Майкл", text)

    def test_no_empty_python_dict_reaches_objective_c(self):
        # The exact call shape that failed; an NSDictionary must be passed.
        for name in ("ocr.py", "mirror.py"):
            source = (SRC / "phone_harness" / name).read_text(encoding="utf-8")
            self.assertNotIn("), {})", source, name)
            self.assertNotIn(", {}, None)", source, name)


@unittest.skipIf(ios is None, "needs macOS and pyobjc")
class OpenAppTypesNoKeyCodes(unittest.TestCase):
    def _phone(self, screen_texts):
        phone = ios.IPhone.__new__(ios.IPhone)
        phone.mirror = mock.Mock()
        phone._screen_text = mock.Mock(return_value=[{"text": t} for t in screen_texts])
        return phone

    def test_name_is_pasted_and_not_retyped_when_spotlight_shows_it(self):
        phone = self._phone(["YouTube", "Search"])
        with mock.patch.object(ios, "_sleep"):
            self.assertEqual(phone._apps_launch("YouTube"), "YouTube")
        calls = phone.mirror.type_text.call_args_list
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], mock.call("YouTube"))          # paste: no keystrokes=True
        self.assertEqual(phone.mirror.press.call_args_list,
                         [mock.call("cmd+3"), mock.call("return")])

    def test_falls_back_to_keystrokes_when_the_paste_did_not_land(self):
        phone = self._phone(["Search", "Siri Suggestions"])
        with mock.patch.object(ios, "_sleep"):
            phone._apps_launch("Notes")
        self.assertEqual(phone.mirror.type_text.call_args_list,
                         [mock.call("Notes"), mock.call("Notes", keystrokes=True)])
        self.assertEqual(phone.mirror.press.call_args_list,
                         [mock.call("cmd+3"), mock.call("cmd+a"), mock.call("delete"),
                          mock.call("return")])

    def test_a_late_spotlight_is_read_again_before_retyping(self):
        phone = self._phone([])
        phone._screen_text.side_effect = [[{"text": "Search"}], [{"text": "Notes"}]]
        with mock.patch.object(ios, "_sleep"):
            phone._apps_launch("Notes")
        self.assertEqual(phone.mirror.type_text.call_args_list, [mock.call("Notes")])
        self.assertEqual(phone._screen_text.call_count, 2)

    def test_a_name_without_key_codes_is_pasted_again_never_typed(self):
        # On the phone: "Калькулятор" fell back to keystrokes and raised
        # "cannot type 'К' via keycodes".
        phone = self._phone(["Search"])
        with mock.patch.object(ios, "_sleep"):
            phone._apps_launch("Калькулятор")
        self.assertEqual(phone.mirror.type_text.call_args_list,
                         [mock.call("Калькулятор"), mock.call("Калькулятор")])

    def test_keystroke_typeable(self):
        self.assertTrue(ios.keystroke_typeable("App Store 2"))
        self.assertFalse(ios.keystroke_typeable("Калькулятор"))
        self.assertFalse(ios.keystroke_typeable("Notes 📝"))

    def test_unreadable_screen_never_retypes(self):
        phone = self._phone([])
        phone._screen_text.side_effect = RuntimeError("capture failed")
        with mock.patch.object(ios, "_sleep"):
            phone._apps_launch("Notes")
        self.assertEqual(phone.mirror.type_text.call_count, 1)

    def test_query_match_ignores_case_and_spaces(self):
        visible = ios.spotlight_query_visible
        self.assertTrue(visible("YouTube", ["youtube"]))
        self.assertTrue(visible("App Store", ["AppStore"]))
        self.assertTrue(visible("Майкл Наки", ["Q Майкл Наки"]))
        self.assertFalse(visible("YouTube", ["нщгегиу"]))
        self.assertTrue(visible("", []))


if __name__ == "__main__":
    unittest.main()
