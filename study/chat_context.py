"""Select portable tutor context from the conversation's ordered messages."""

import json
import re
from collections import Counter
from dataclasses import dataclass

RECENT_HISTORY_BYTES = 24_000
LOCAL_RECENT_HISTORY_BYTES = 6_000
QUESTION_BOUNDARY = "\nLearner question:\n"

LEARNER_PREFERENCE = re.compile(
    r"\b(?:from now on|I prefer|I meant|I already (?:know|understand)|correction\b|"
    r"(?:hints?|code) only|no (?:spoilers?|code|solutions?)|"
    r"(?:do not|don['’]t|never) (?:show|use|give|reveal|tell)|"
    r"please (?:only|always|keep)|instead,? (?:use|show|give))\b", re.I
)
COMMON_WORDS = frozenset(
    "and are about can could did does earlier explain for from how message please said that "
    "the then this what why with you your".split()
)


def _message(history, number):
    row = history[number - 1]
    message = {"number": number, "role": row["role"], "content": row["content"]}
    for key in ("provider", "model", "language", "execution_observation"):
        if row.get(key):
            message[key] = row[key]
    return message


def _size(value):
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def local_exercise(spec, filename, solution):
    """Keep large on-disk inputs available without prefilling them on every local turn."""
    cases = spec.get("cases", [])
    if _size(cases) > 8_000:
        examples = []
        for case in cases:
            if len(examples) == 2:
                break
            if _size(case) <= 2_000:
                examples.append(case)
        spec = {**spec, "cases": examples, "case_count": len(cases),
                "all_cases_file": filename.rsplit("/", 1)[0] + "/problem.json"}
    if len(solution.encode("utf-8")) > 16_000:
        solution = {"file": filename, "excerpt": _excerpt(solution),
                    "instructions": "Read the relevant lines of the current solution from this file."}
    return spec, solution


def _excerpt(content, preference=None):
    encoded = content.encode("utf-8")
    if len(encoded) <= 500:
        return content
    if preference:
        start = preference.start()
        before = content[:start].encode("utf-8")
        after = content[start:].encode("utf-8")
        return ((" […] " if len(before) > 125 else "") + before[-125:].decode("utf-8", "ignore")
                + after[:355].decode("utf-8", "ignore") + (" […] " if len(after) > 355 else ""))
    return encoded[:330].decode("utf-8", "ignore") + " […] " + encoded[-160:].decode("utf-8", "ignore")


def _matching_passage(content, terms):
    """Quote an exact passage near a distinctive term in a large earlier message."""
    passages = []
    frequencies = Counter()
    for match in re.finditer(r"[^\n]{1,400}", content):
        found = terms.intersection(re.findall(r"\w{3,}", match.group().casefold()))
        if found:
            passages.append((match, found))
            frequencies.update(found)
    if not passages:
        return None
    best, _ = max(passages, key=lambda item: sum(1 / frequencies[t] for t in item[1]))
    return content[max(0, best.start() - 160):best.end() + 160]


def _recent_context(history, previous_refs, requested_refs, recent_bytes, seen):
    # Count the serialized UTF-8 text so large code blocks and non-ASCII text
    # cannot crowd the current exercise out of a local model's request.
    remaining = recent_bytes
    if recent_bytes < RECENT_HISTORY_BYTES:
        # "Why that line?" often follows a long answer. Keep the last exchange
        # verbatim when it fits the ordinary replay budget.
        last_exchange = range(max(1, len(history) - 1), len(history) + 1)
        exchange_size = sum(_size(_message(history, n)) + 2 for n in last_exchange)
        remaining = max(remaining, min(RECENT_HISTORY_BYTES, exchange_size))
    recent = []
    omitted_refs = False
    for number in range(len(history), seen, -1):
        record = _message(history, number)
        size = _size(record) + 2
        if size > remaining:
            break
        remaining -= size
        row = history[number - 1]
        if row.get("role") == "user" and row.get("references"):
            references = requested_refs.get(number) or previous_refs(row["references"])
            ref_size = _size(references) + 24
            if ref_size <= remaining:
                record["earlier_references"] = references
                remaining -= ref_size
            else:
                omitted_refs = True
        recent.append(record)

    older = len(history) - len(recent)
    context = {}
    if seen:
        context["native_thread_through_message"] = seen
    if older > seen:
        # These are extracts of the learner's actual words. Keep the opening
        # exchange and the turns immediately before the verbatim window.
        preferences = {}
        for number in range(older, seen, -1):
            row = history[number - 1]
            if row["role"] == "user" and (match := LEARNER_PREFERENCE.search(row["content"])):
                preferences[number] = match
                if len(preferences) == 3:
                    break
        numbers = sorted({seen + 1, min(seen + 2, older), *preferences, *range(max(seen + 1, older - 3), older + 1)})
        extracts = []
        for number in numbers:
            record = _message(history, number)
            record["content"] = _excerpt(record["content"], preferences.get(number))
            extracts.append(record)
        context["earlier_chat"] = {"excerpts": extracts, "through_message": older}
    context["history"] = recent[::-1]
    return context, older, omitted_refs


@dataclass
class PreparedHistory:
    context: dict
    older: int
    omitted_refs: bool
    images: dict
    words: dict


def prepare_local_history(history, previous_refs, images):
    context, older, omitted = _recent_context(history, previous_refs, {}, LOCAL_RECENT_HISTORY_BYTES, 0)
    # Bound the optional index. Unindexed messages still participate in recall on Send.
    words = {}
    budget = 256_000
    for number in range(older, 0, -1):
        content = history[number - 1]["content"]
        budget -= len(content)
        if budget < 0:
            break
        words[number] = set(re.findall(r"\w{3,}", content.casefold()))
    return PreparedHistory(context, older, omitted, images, words)


def conversation_context(history, question, previous_refs, *, recent_bytes=RECENT_HISTORY_BYTES, seen=0,
                         prepared=None, images=None):
    """Apply question-specific recall to the current revision of the portable history."""
    for row in history:
        if (not isinstance(row, dict) or row.get("role") not in ("user", "assistant")
                or not isinstance(row.get("content"), str)):
            raise ValueError("History messages require a role and text content.")
    requested = dict.fromkeys(int(n) for n in re.findall(r"\bmessage\s+#?([1-9]\d{0,8})\b", question, re.I))
    requested_refs = {}
    for number in requested:
        if 1 <= number <= len(history):
            row = history[number - 1]
            if row["role"] == "user" and row.get("references"):
                requested_refs[number] = previous_refs(row["references"])

    if prepared is not None and not requested_refs and images is not None and not images:
        context, older, omitted_refs = dict(prepared.context), prepared.older, prepared.omitted_refs
        images.update(prepared.images)
    else:
        context, older, omitted_refs = _recent_context(history, previous_refs, requested_refs, recent_bytes, seen)

    if older:
        # Explicit numbers win. A topical follow-up can also bring back an
        # older answer without requiring the learner to know its number.
        terms = set(re.findall(r"\w{3,}", question.casefold()))
        terms -= COMMON_WORDS
        matches = []
        if terms:
            for number in range(seen + 1, older + 1):
                words = prepared.words.get(number) if prepared else None
                if words is None:
                    words = set(re.findall(r"\w{3,}", history[number - 1]["content"].casefold()))
                score = len(terms & words)
                if score:
                    matches.append((score, number))
        candidates = dict.fromkeys([*requested, *(n for _, n in sorted(matches, reverse=True)[:2])])
        recalled = []
        remaining = 8_000
        for number in candidates:
            if not 1 <= number <= older:
                continue
            record = _message(history, number)
            if number in requested_refs:
                record["earlier_references"] = requested_refs[number]
            size = _size(record) + 2
            if size > remaining:
                if not terms:
                    continue
                passage = _matching_passage(record["content"], terms)
                if not passage:
                    continue
                record = {"number": number, "role": record["role"], "matching_excerpt": passage}
                size = _size(record) + 2
                if size > remaining:
                    continue
            recalled.append(record)
            remaining -= size
        if recalled:
            context["recalled_messages"] = recalled
    return context, bool(older or omitted_refs)


def transcript_prompt(directory, history, prompt, *, relative_to):
    """Expose one conversation to the current provider for exact long-range recall."""
    path = directory / "chat-history.jsonl"
    with path.open("w", encoding="utf-8") as stream:
        for number, row in enumerate(history, 1):
            record = _message(history, number)
            if row.get("references"):
                record["references"] = row["references"]
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    instructions = ("\nUse the numbered messages and quoted passages above when they contain the answer. "
                    "For missing detail, read the relevant line or search "
                    + path.relative_to(relative_to).as_posix()
                    + ". Each JSON line is one numbered previous message with its references. "
                      "Earlier messages are background. Answer the current learner question.")
    before, separator, question = prompt.partition(QUESTION_BOUNDARY)
    if separator:
        return before + instructions + separator + question
    return instructions.strip() + "\n\n" + prompt
