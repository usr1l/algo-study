"""Prepare the committed conversation for Qode while the learner composes a question."""
import threading
import time

from . import attachments, chat_context, conversations, judge


class LocalHandoff:
    def __init__(self, ttl=45):
        self.ttl = ttl
        self.lock = threading.Lock()
        self.key = self.value = None
        self.expires = 0

    def clear(self):
        with self.lock:
            self.key = self.value = None

    def get(self, slug, revision):
        with self.lock:
            if self.key == (slug, revision) and time.monotonic() < self.expires:
                return self.value
            return None

    def prepare(self, root, slug, language):
        snapshot = conversations.read(root, slug, language)
        key = (slug, snapshot["revision"])
        with self.lock:
            if self.key == key and time.monotonic() < self.expires:
                return
            self.key, self.value = key, None
            self.expires = time.monotonic() + self.ttl
        images = {}
        filename = f"problems/{slug}/{judge.FILES[judge.canonical_language(language)]}"

        def previous_refs(refs):
            return attachments.prepare_references(root, refs, filename, "qode", images, historical=True)

        try:
            value = chat_context.prepare_local_history(snapshot["messages"], previous_refs, images)
        except Exception:
            with self.lock:
                if self.key == key:
                    self.key = None
            raise
        with self.lock:
            if self.key == key:
                self.value = value
