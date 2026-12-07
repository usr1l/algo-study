"""Loopback-only HTTP interface to the same working files and judge as the CLI."""
import base64
import binascii
import hashlib
import json
import mimetypes
import os
import secrets
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import attachments, case_generation, codex_models, codex_usage, conversations, flight, formatting, importer, judge, progress, solution_history, tutor, videos, workspace
from .codex_preparation import CodexPreparation
from .local_handoff import LocalHandoff


WEB = Path(__file__).resolve().parent.parent / "web"


class StudyServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, root, port):
        self.root = Path(root).resolve()
        self.codex_preparation = CodexPreparation()
        self.local_handoff = LocalHandoff()
        self.dev_boot = str(time.time_ns()) if os.environ.get("ALGO_STUDY_DEV") == "1" else None
        super().__init__(("127.0.0.1", port), Handler)

    def server_close(self):
        self.codex_preparation.close()
        super().server_close()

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

    def send_body(self, status, content_type, data, *, style_nonce=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        styles = f"'self' 'nonce-{style_nonce}'" if style_nonce else "'self'"
        self.send_header("Content-Security-Policy", f"default-src 'self'; script-src 'self'; style-src {styles}; img-src 'self' data: blob:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        if self.command != "HEAD":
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
            if method in {"GET", "HEAD"}:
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
                if parsed.path == "/api/ask" and self.headers.get("Accept") == "application/x-ndjson":
                    self.stream_ask(data)
                else:
                    self.json(self.write_route(parsed.path, data))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (workspace.EditConflict, conversations.Conflict) as exc:
            self.json({"error": str(exc)}, 409)
        except (ValueError, KeyError, TypeError, FileNotFoundError, FileExistsError) as exc:
            self.json({"error": str(exc)}, 400)
        except LookupError as exc:
            self.json({"error": str(exc)}, 404)
        except (RuntimeError, OSError) as exc:
            self.json({"error": str(exc)}, 502)

    def stream_ask(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        connected = True

        def emit(event):
            nonlocal connected
            if connected:
                try:
                    self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    # Finish the original transaction so a reconnect can recover it by request ID.
                    connected = False
        try:
            emit({"type": "status", "text": "Preparing tutor context…"})
            if "request_id" not in data:
                raise ValueError("A streaming turn requires a request ID.")
            snapshot = self.write_route("/api/ask", data, emit=emit)
            emit({"type": "done", "snapshot": snapshot})
        except (workspace.EditConflict, conversations.Conflict) as error:
            emit({"type": "error", "status": 409, "text": str(error)})
        except (ValueError, KeyError, TypeError, FileNotFoundError) as error:
            emit({"type": "error", "status": 400, "text": str(error)})
        except (RuntimeError, OSError) as error:
            emit({"type": "error", "status": 502, "text": str(error)})

    def do_GET(self):
        self.handle_route("GET")

    def do_HEAD(self):
        self.handle_route("HEAD")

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
            completed = progress.completed(root)
            for item in problems:
                item["completed"] = item["slug"] in completed
            self.json({"problems": problems, "warnings": [str(error) for error in warnings],
                       "flight_queue": progress.flight_queue(root)})
        elif path == "/api/problem":
            with workspace.editing(root):
                data = workspace.open_solution(root, params["slug"][0], params["language"][0])
            self.json(data)
        elif path == "/api/passing-solutions":
            slug = params["slug"][0]
            judge.get_problem(root, slug)
            if "id" in params:
                self.json({"code": solution_history.read(root, slug, int(params["id"][0]))})
            else:
                self.json({"versions": solution_history.versions(root, slug)})
        elif path == "/api/conversation":
            self.json(conversations.read(root, params["slug"][0], params["language"][0]))
        elif path == "/api/models":
            self.json(tutor.model_inventory(root))
        elif path == "/api/codex-models":
            self.json(codex_models.catalog(root))
        elif path == "/api/codex-usage":
            self.json(codex_usage.read(root))
        elif path == "/api/tutor-image":
            image, mime = attachments.image_file(root, params["id"][0])
            self.send_body(200, mime, image.read_bytes())
        elif path == "/api/video":
            videos.stream(self, videos.video_file(root, params["slug"][0], params.get("collection", ["problems"])[0]))
        elif path == "/api/courses":
            self.json({key: videos.course_catalog(root, key) for key in videos.COURSE_FOLDERS})
        elif path == "/api/system-design":
            self.json(videos.course_catalog(root, "system-design"))
        elif path in {"/", "/index.html", "/style.css", "/app.js", "/layout.js", "/offline-hints.js", "/passing-solutions.js", "/references.js",
                      "/flight-queue.js", "/solution-editor.js", "/vendor/editor-kit.min.js",
                      "/composer-code.js", "/voice-input.js", "/message-actions.js", "/message-icons.svg",
                      "/qode-picker.js", "/tutor-stream.js", "/markdown.js", "/vendor/markdown-it-15.0.3.min.js", "/references.css", "/conversations.js", "/codex-picker.js", "/codex-usage.js", "/video.js", "/courses.js"}:
            asset = WEB / (path[1:] or "index.html")
            mime = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
            content = asset.read_bytes()
            nonce = None
            if asset.name == "index.html":
                nonce = secrets.token_urlsafe(18)
                content = content.replace(b"{{EDITOR_STYLE_NONCE}}", nonce.encode(), 1)
            if asset.name == "index.html" and self.server.dev_boot:
                version = self.server.dev_versions()
                script = (f'<script defer src="/dev-reload.js" data-page="{version["page"]}" '
                          f'data-css="{version["css"]}"></script>')
                content = content.replace(b"</head>", script.encode() + b"</head>", 1)
            self.send_body(200, mime + "; charset=utf-8", content, style_nonce=nonce)
        else:
            self.json({"error": "Unknown path"}, 404)

    def write_route(self, path, data, *, emit=None):
        root = self.server.root
        if path == '/api/codex-prepare':
            if not data.get('slug'):
                return {'available': False}
            return {'available': conversations.prepare_codex(root, self.server.codex_preparation,
                                                             data['slug'], data['model'])}
        if path == '/api/qode-prepare':
            self.server.local_handoff.prepare(root, data['slug'], data['language'])
            return {'available': True}
        if path == "/api/format":
            return {"code": formatting.format_source(data["language"], data["code"])}
        if path == "/api/completion":
            progress.update(root, [data["slug"]], data["completed"])
            return {"completed": data["completed"]}
        if path == "/api/flight-queue":
            return {"flight_queue": progress.star(root, data["slug"], data["starred"])}
        if path == "/api/flight-check":
            return flight.check(root, data["slugs"], data["language"])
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
            return {"case": workspace.add_case(root, data["slug"], data["args"], data["expected"], data.get("name"))}
        if path == "/api/generate-case":
            return {"case": case_generation.generate(root, data["slug"], data.get("kind", "random"), data.get("seen", []))}
        if path == "/api/conversation/import":
            return conversations.import_history(root, data["slug"], data["language"], data["imports"])
        if path == "/api/conversation/clear":
            snapshot = conversations.clear(root, data["slug"], data["language"], data["scope"])
            self.server.local_handoff.clear()
            return snapshot
        if path not in {"/api/save", "/api/run", "/api/probe", "/api/ask"}:
            raise LookupError("Unknown path")
        slug, language = data["slug"], data["language"]
        if path == "/api/ask":
            options = codex_models.overrides(data.get("reasoning_effort"), data.get("speed"))
            request_id = data.get("request_id")
            if request_id is None:
                # Older clients supplied their own history and expected only an answer.
                snapshot = conversations.read(root, slug, language)
                if not snapshot["messages"] and data.get("history"):
                    key = json.dumps([slug, language, data["provider"], data.get("model") or "", data.get("skill") or ""])
                    snapshot = conversations.import_history(root, slug, language, [{"key": key, "messages": data["history"]}])
                revision = snapshot["revision"]
            else:
                revision = data["revision"]
            result = conversations.send(root, slug, language, provider=data["provider"], model=data.get("model"),
                                        question=data["question"], request_id=request_id if request_id is not None else secrets.token_hex(16),
                                        revision=revision, skill=data.get("skill"), report=data.get("report"),
                                        references=data.get("references"), emit=emit,
                                        preparation=self.server.codex_preparation, handoffs=self.server.local_handoff, **options)
            return result if request_id is not None else {"answer": result["answer"]}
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
        print(f"LeetCode Practice is running at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
