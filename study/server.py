"""Loopback-only HTTP interface to the same working files and judge as the CLI."""
import base64
import binascii
import hashlib
import json
import mimetypes
import os
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import attachments, importer, judge, tutor, workspace


WEB = Path(__file__).resolve().parent.parent / "web"


class StudyServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, root, port):
        self.root = Path(root).resolve()
        self.dev_boot = str(time.time_ns()) if os.environ.get("ALGO_STUDY_DEV") == "1" else None
        super().__init__(("127.0.0.1", port), Handler)

    def dev_versions(self):
        page = hashlib.sha256(self.dev_boot.encode())
        css = hashlib.sha256()
        for path in sorted(WEB.iterdir()):
            if path.suffix in {".html", ".js", ".css"}:
                digest = css if path.suffix == ".css" else page
                digest.update(f"{path.name}:{path.stat().st_mtime_ns};".encode())
        return {"page": page.hexdigest()[:16], "css": css.hexdigest()[:16]}


class Handler(BaseHTTPRequestHandler):
    def log_request(self, *args):
        if getattr(self, "path", None) != "/api/dev-version" or not self.server.dev_boot:
            super().log_request(*args)

    def send_body(self, status, content_type, data):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json(self, value, status=200):
        self.send_body(status, "application/json; charset=utf-8",
                       json.dumps(value, ensure_ascii=False, allow_nan=False).encode())

    def handle_route(self, method):
        try:
            # Host validation also prevents a rebinding origin from reading the app.
            hosts = {f"{host}:{self.server.server_port}" for host in ("localhost", "127.0.0.1")}
            host = self.headers.get("Host")
            origin = self.headers.get("Origin")
            if host not in hosts or (origin and origin != f"http://{host}"):
                self.json({"error": "Open the app using its localhost address."}, 403)
                return
            parsed = urlsplit(self.path)
            if method == "GET":
                self.read_route(parsed.path, parse_qs(parsed.query))
            else:
                if self.headers.get_content_type() != "application/json":
                    self.json({"error": "Use application/json."}, 415)
                    return
                size = int(self.headers.get("Content-Length", -1))
                if not 0 < size <= 16 * 1024 * 1024:
                    self.json({"error": "Expected a JSON body of at most 16 MiB."}, 413)
                    return
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object.")
                self.json(self.write_route(parsed.path, data))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except workspace.EditConflict as exc:
            self.json({"error": str(exc)}, 409)
        except (ValueError, KeyError, TypeError, FileNotFoundError, FileExistsError) as exc:
            self.json({"error": str(exc)}, 400)
        except LookupError as exc:
            self.json({"error": str(exc)}, 404)
        except (RuntimeError, OSError) as exc:
            self.json({"error": str(exc)}, 502)

    def do_GET(self):
        self.handle_route("GET")

    def do_POST(self):
        self.handle_route("POST")

    def read_route(self, path, params):
        root = self.server.root
        if path == "/api/dev-version" and self.server.dev_boot:
            self.json(self.server.dev_versions())
        elif path == "/dev-reload.js" and self.server.dev_boot:
            self.send_body(200, "text/javascript; charset=utf-8", (WEB / "dev-reload.js").read_bytes())
        elif path == "/api/problems":
            warnings = []
            problems = judge.list_problems(root, on_error=warnings.append)
            self.json({"problems": problems, "warnings": [str(error) for error in warnings]})
        elif path == "/api/problem":
            with workspace.editing(root):
                data = workspace.open_solution(root, params["slug"][0], params["language"][0])
            self.json(data)
        elif path == "/api/models":
            self.json({"models": tutor.list_models(root)})
        elif path == "/api/tutor-image":
            image, mime = attachments.image_file(root, params["id"][0])
            self.send_body(200, mime, image.read_bytes())
        elif path in {"/", "/index.html", "/style.css", "/app.js", "/layout.js", "/references.js", "/references.css"}:
            asset = WEB / (path[1:] or "index.html")
            mime = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
            content = asset.read_bytes()
            if asset.name == "index.html" and self.server.dev_boot:
                version = self.server.dev_versions()
                script = (f'<script defer src="/dev-reload.js" data-page="{version["page"]}" '
                          f'data-css="{version["css"]}"></script>')
                content = content.replace(b"</head>", script.encode() + b"</head>", 1)
            self.send_body(200, mime + "; charset=utf-8", content)
        else:
            self.json({"error": "Unknown path"}, 404)

    def write_route(self, path, data):
        root = self.server.root
        if path == "/api/import":
            with workspace.editing(root):
                return {"problem": judge.create_problem(root, data["problem"])}
        if path == "/api/tutor-image":
            return attachments.store_image(root, data["filename"], data["data"])
        if path == "/api/image":
            suffix = Path(data["filename"]).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                raise ValueError("Choose a PNG, JPEG, or WebP image.")
            try:
                binary = base64.b64decode(data["data"], validate=True)
            except (binascii.Error, TypeError) as exc:
                raise ValueError("Invalid base64 image.") from exc
            with tempfile.TemporaryDirectory() as tmp:
                image = Path(tmp) / ("problem" + suffix)
                image.write_bytes(binary)
                return {"draft": importer.draft_image(root, image, data.get("provider", "codex"))}
        if path == "/api/load-model":
            return {"message": tutor.load_model(root, data["model"])}
        if path == "/api/case":
            return {"case": workspace.add_case(root, data["slug"], data["args"], data["expected"])}
        if path not in {"/api/save", "/api/run", "/api/probe", "/api/ask"}:
            raise LookupError("Unknown path")
        slug, language = data["slug"], data["language"]
        if path == "/api/ask":
            return {"answer": tutor.ask(root, slug, language, data["provider"], data.get("model"),
                                        data["question"], data.get("history", []), data.get("skill"),
                                        report=data.get("report"), references=data.get("references"))}
        with workspace.editing(root):
            if path == "/api/probe":
                judge.validate_args(judge.get_problem(root, slug), data["args"])
            elif path == "/api/run" and data.get("cases") is not None:
                judge.validate_cases(judge.get_problem(root, slug), data["cases"])
            result = {}
            if "code" in data or path == "/api/save":
                result["revision"] = workspace.save_solution(root, slug, language, data["code"],
                                                             data.get("revision"))
            if path == "/api/run":
                result.update(judge.run_problem(root, slug, language, data.get("cases")))
            elif path == "/api/probe":
                result.update(judge.run_probe(root, slug, language, data["args"]))
            return result


def serve(root, port):
    with StudyServer(root, port) as server:
        print(f"Algo Study is running at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
