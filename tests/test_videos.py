"""Check the player endpoint against a temporary archive, including seek requests."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from study.server import StudyServer


class WalkthroughTest(unittest.TestCase):
    def setUp(self):
        archive = tempfile.TemporaryDirectory()
        self.addCleanup(archive.cleanup)
        self.folder = Path(archive.name)
        env = patch.dict(os.environ, ALGO_STUDY_VIDEO_DIR=archive.name)
        env.start()
        self.addCleanup(env.stop)
        root = Path(__file__).resolve().parents[1]
        server = StudyServer(root, 0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/api/video?slug=two-sum"

    def test_only_final_matched_file_is_served(self):
        for name in ("003 - two-sum [KLlXCFG5TnA].f136.mp4", "003 - two-sum [wrongVID000].mp4",
                     "003 - two-sum [KLlXCFG5TnA].mp4.part"):
            (self.folder / name).write_bytes(b"intermediate")
        with self.assertRaises(HTTPError) as missing:
            urlopen(self.url)
        self.assertEqual(missing.exception.code, 404)
        final = self.folder / "003 - two-sum [KLlXCFG5TnA].mp4"
        final.write_bytes(b"0123456789")
        with urlopen(Request(self.url, method="HEAD")) as response:
            self.assertEqual(response.headers["Content-Type"], "video/mp4")
            self.assertEqual(response.headers["Content-Length"], "10")
            self.assertEqual(response.headers["Accept-Ranges"], "bytes")
            self.assertEqual(response.read(), b"")
        with urlopen(self.url) as response:
            self.assertEqual(response.read(), final.read_bytes())
        for spec, span, data in [("0-0", "0-0", b"0"), ("7-", "7-9", b"789"), ("-2", "8-9", b"89"),
                                 ("6-20", "6-9", b"6789")]:
            with urlopen(Request(self.url, headers={"Range": "bytes=" + spec})) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.headers["Content-Range"], f"bytes {span}/10")
                self.assertEqual(response.read(), data)
        for spec in ("11-", "3-1", "-0", ""):
            with self.assertRaises(HTTPError) as invalid:
                urlopen(Request(self.url, headers={"Range": "bytes=" + spec}))
            self.assertEqual(invalid.exception.code, 416)
            self.assertEqual(invalid.exception.headers["Content-Range"], "bytes */10")

    def test_system_design_catalog_and_media_are_separate(self):
        base = self.url.split("/api/")[0]
        with urlopen(base + "/api/system-design") as response:
            catalog = json.load(response)
        sections = catalog["sections"]
        self.assertEqual([len(s["lessons"]) for s in sections[:2]], [21, 10])
        public = [lesson["video_id"] for s in sections for lesson in s["lessons"] if "video_id" in lesson]
        self.assertEqual(len(set(public)), 9)
        folder = self.folder / "System Design"
        folder.mkdir()
        leaf = "001 - computer-architecture [758506440].mp4"
        (self.folder / leaf).write_bytes(b"other collection")
        url = base + "/api/video?collection=system-design&slug=computer-architecture"
        with self.assertRaises(HTTPError) as missing:
            urlopen(url)
        self.assertEqual(missing.exception.code, 404)
        (folder / leaf).write_bytes(b"public lesson")
        with urlopen(Request(url, headers={"Range": "bytes=0-5"})) as response:
            self.assertEqual(response.read(), b"public")
        with self.assertRaises(HTTPError) as course_only:
            urlopen(base + "/api/video?collection=system-design&slug=design-discord")
        self.assertEqual(course_only.exception.code, 404)


    def test_other_courses_catalog_and_dsa_video_ranges(self):
        base = self.url.split("/api/")[0]
        collection = "data-structures-and-algorithms"
        with urlopen(base + "/api/courses") as response:
            courses = json.load(response)
        with urlopen(base + "/api/system-design") as original:
            self.assertEqual(courses["system-design"], json.load(original))
        lessons = [lesson for section in courses[collection]["sections"] for lesson in section["lessons"]]
        self.assertEqual([lesson["slug"] for lesson in lessons],
                         ["introduction", "ram", "singly-linked-lists", "kadanes-algorithm"])
        folder = self.folder / "Data Structures and Algorithms"
        folder.mkdir()
        for index, lesson in enumerate(lessons, 1):
            name = f"{index:03} - {lesson['slug']} [{lesson['video_id']}].mp4"
            data = lesson["title"].encode()
            (folder / name).write_bytes(data)
            url = f"{base}/api/video?collection={collection}&slug={lesson['slug']}"
            with urlopen(Request(url, headers={"Range": "bytes=0-2"})) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.headers["Content-Type"], "video/mp4")
                self.assertEqual(response.read(), data[:3])
            with self.assertRaises(HTTPError) as wrong_tab:
                urlopen(url.replace(collection, "system-design"))
            self.assertEqual(wrong_tab.exception.code, 404)
