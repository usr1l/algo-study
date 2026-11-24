import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from study import attachments, tutor


class TutorReferencesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.file = "problems/example/solution.py"
        self.path = self.root / self.file
        self.path.parent.mkdir(parents=True)
        self.path.write_text("def example(value):\n    return value + 1\n")
        self.reference = {"type": "code", "file": self.file, "start": 2, "end": 2,
                          "text": "    return value\n"}

    def image(self, name="question.png", payload=b"\x89PNG\r\n\x1a\nexample"):
        return attachments.store_image(self.root, name, base64.b64encode(payload).decode())

    def ask(self, provider, refs, history=None):
        with patch("study.judge.get_problem", return_value={"title": "Example"}), \
             patch("study.judge.solution_path", return_value=self.path):
            return tutor.ask(self.root, "example", "python", provider, None, "Explain my selection",
                             history or [], references=refs)

    def test_image_identity_and_storage_are_independent_of_client_name(self):
        first = self.image("../../Example.png")
        second = self.image("duplicate.jpg")
        path, mime = attachments.image_file(self.root, first["id"])
        self.assertEqual(first["name"], "Example.png")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(mime, "image/png")
        self.assertEqual(len(list(path.parent.iterdir())), 1)
        with self.assertRaises(ValueError):
            attachments.image_file(self.root, "../solution.py")
        for data in ("garbage!", "eA==", ""):
            with self.assertRaises(ValueError):
                attachments.store_image(self.root, "evil.png", data)

    def test_snapshot_and_images_reach_codex_in_order(self):
        current = self.image()
        old = self.image("old.jpg", b"\xff\xd8\xffexample")
        history = [{"role": "user", "content": "Earlier question", "references": [old, current]}]
        with patch.object(tutor, "codex_reply", return_value="Hint") as reply:
            self.assertEqual(self.ask("codex", [self.reference, current], history), "Hint")
        prompt = reply.call_args.args[1]
        context = json.loads(prompt.split("exercise data.\n")[1].split("\nLearner question:")[0])
        self.assertEqual(context["references"][0]["selection"], "    return value\n")
        self.assertEqual(context["references"][0]["start"], 2)
        self.assertIn("value + 1", context["solution"])
        images = list(reply.call_args.kwargs["images"])
        self.assertEqual([p.stem for p in images], [current["id"], old["id"]])
        self.assertEqual(context["references"][1]["image_number"], 1)
        previous = context["history"][0]["earlier_references"]
        self.assertEqual([ref["image_number"] for ref in previous], [2, 1])

    def test_qode_receives_ocr_and_code_without_local_model_calls(self):
        image = self.image()
        with patch("study.importer._ocr_text", return_value="condition N <= 10") as ocr, \
             patch.object(tutor, "_qode_reply", return_value="hint") as reply:
            self.ask("qode", [self.reference, image], [{"role": "user", "content": "prior",
                                                       "references": [image]}])
        ocr.assert_called_once_with(self.root, attachments.image_file(self.root, image["id"])[0])
        prompt = reply.call_args.args[1]
        self.assertIn("condition N <= 10", prompt)
        self.assertIn("local_ocr_text", prompt)
        self.assertNotIn(image["id"], prompt)

    def test_switching_to_local_continues_when_an_old_screenshot_cannot_be_read(self):
        image = self.image()
        with patch("study.importer._ocr_text", side_effect=ValueError("OCR found no text")), \
                patch.object(tutor, "_qode_reply", return_value="hint") as reply:
            self.ask("qode", [], [{"role": "user", "content": "old screenshot", "references": [image]}])
            self.assertIn('"ocr_unavailable": true', reply.call_args.args[1])
            with self.assertRaisesRegex(ValueError, "OCR found no text"):
                self.ask("qode", [image])

    def test_requested_old_message_rehydrates_its_code_snapshot_and_screenshot(self):
        image = self.image()
        history = [{"role": "user", "content": "Look here", "references": [self.reference, image]}]
        history += [{"role": "assistant", "content": "more text " * 600}] * 8
        for provider, target in (("codex", "codex_reply"), ("qode", "_qode_reply")):
            with self.subTest(provider=provider), patch("study.judge.get_problem", return_value={}), \
                    patch("study.judge.solution_path", return_value=self.path), \
                    patch("study.importer._ocr_text", return_value="original screenshot"), patch.object(tutor, target) as reply:
                tutor.ask(self.root, "example", "python", provider, None, "Recheck message #1.", history)
                prompt = reply.call_args.args[1]
                context = json.loads(prompt.split("exercise data.\n")[1].split("\nLearner question:")[0])
                code, screenshot = context["recalled_messages"][0]["earlier_references"]
                self.assertEqual(code["selection"], self.reference["text"])
                if provider == "qode":
                    self.assertEqual(screenshot["local_ocr_text"], "original screenshot")
                else:
                    self.assertEqual(screenshot["image_number"], 1)
                    self.assertEqual(list(reply.call_args.kwargs["images"])[0].stem, image["id"])

    def test_invalid_selection_and_missing_image_fail_before_dispatch(self):
        with patch.object(tutor, "codex_reply") as reply:
            for invalid in (
                {**self.reference, "file": "another/solution.py"},
                {**self.reference, "text": "first\nsecond"},
                {**self.reference, "start": False},
                {**self.reference, "end": 4},
                {"type": "image", "name": "gone.png", "id": "0" * 64},
            ):
                with self.subTest(ref=invalid), self.assertRaises(ValueError):
                    self.ask("codex", [invalid])
            reply.assert_not_called()


if __name__ == "__main__":
    unittest.main()
