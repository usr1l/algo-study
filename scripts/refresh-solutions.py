"""Build the offline Solutions shelf from a pinned, MIT-licensed NeetCode release."""
import argparse
import io
import json
from pathlib import Path
import re
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
REV = "2736633bf3d8a81115b10f299306be91cf822f39"
SOURCE = f"https://github.com/neetcode-gh/leetcode/blob/{REV}/"
LANGUAGES = ("python", "javascript", "typescript", "java")
# Reviewed editorial section numbers for this specific release. Prefer running time,
# then working space under the exercise constraints. Do not pad a problem with slower methods.
PICKS = """
contains-duplicate 3 4
valid-anagram 2 3
two-sum 4 3
group-anagrams 2
top-k-frequent-elements 3
encode-and-decode-strings 2
product-of-array-except-self 4
valid-sudoku 3 2
longest-consecutive-sequence 3 4
valid-palindrome 2
two-sum-ii-input-array-is-sorted 4
3sum 3
container-with-most-water 2
trapping-rain-water 4
best-time-to-buy-and-sell-stock 2 3
longest-unique-window 3 2
longest-repeating-character-replacement 3
permutation-in-string 3
minimum-window-substring 2
sliding-window-maximum 5
binary-search 2 3 4 5
search-a-2d-matrix 4 3
koko-eating-bananas 2
find-minimum-in-rotated-sorted-array 2 3
search-in-rotated-sorted-array 4 3 2
time-based-key-value-store 3
median-of-two-sorted-arrays 4
reverse-linked-list 2
merge-two-sorted-lists 2
linked-list-cycle 2
reorder-list 3
remove-nth-node-from-end-of-list 4 2
copy-list-with-random-pointer 4 5
add-two-numbers 2
find-the-duplicate-number 7
lru-cache 2 3
merge-k-sorted-lists 6
reverse-nodes-in-k-group 2
valid-brackets 2
min-stack 3
evaluate-reverse-polish-notation 4
daily-temperatures 3
car-fleet 2
largest-rectangle-in-histogram 5 4
invert-tree 2 3
maximum-depth-of-binary-tree 1 2
diameter-of-binary-tree 2
balanced-binary-tree 2
same-tree 1 2
subtree-of-another-tree 2
lowest-common-ancestor-of-a-binary-search-tree 2
binary-tree-level-order-traversal 2 1
binary-tree-right-side-view 1 2
count-good-nodes-in-binary-tree 1
validate-binary-search-tree 2
kth-smallest-element-in-a-bst 4
construct-binary-tree-from-preorder-and-inorder-traversal 4
binary-tree-maximum-path-sum 2
serialize-and-deserialize-binary-tree 1 2
implement-trie-prefix-tree 2 1
design-add-and-search-words-data-structure 2
word-search-ii 3
subsets 1 2 3
combination-sum 2
combination-sum-ii 4
permutations 5
subsets-ii 2 3 4
generate-parentheses 2
word-search 3
palindrome-partitioning 1 2
letter-combinations-of-a-phone-number 1
n-queens 4
kth-largest-element-in-a-stream 2
last-stone-weight 4
k-closest-points-to-origin 4
kth-largest-element-in-an-array 4
task-scheduler 4 3
design-twitter 3
find-median-from-data-stream 2
number-of-islands 1 2
max-area-of-island 1 2
clone-graph 1 2
walls-and-gates 3
rotting-oranges 1
pacific-atlantic-water-flow 2 3
surrounded-regions 1 2
course-schedule 1 2
course-schedule-ii 1 2 3
graph-valid-tree 1 2
number-of-connected-components-in-an-undirected-graph 1 2
redundant-connection 2 3
word-ladder 4
network-delay-time 5
reconstruct-itinerary 3 2
min-cost-to-connect-all-points 3
swim-in-rising-water 5
alien-dictionary 2 1
cheapest-flights-within-k-stops 2
climbing-stairs 5
min-cost-climbing-stairs 4
house-robber 4
house-robber-ii 4
longest-palindromic-substring 4
palindromic-substrings 5
decode-ways 4
coin-change 3
maximum-product-subarray 3 4
word-break 6
longest-increasing-subsequence 7
partition-equal-subset-sum 7
unique-paths 6
longest-common-subsequence 4 5
best-time-to-buy-and-sell-stock-with-cooldown 4
coin-change-ii 4 5
target-sum 4
interleaving-string 4 5
longest-increasing-path-in-a-matrix 3 2
distinct-subsequences 5
edit-distance 5
burst-balloons 3 2
regular-expression-matching 5
maximum-subarray 6 5
jump-game 4
jump-game-ii 4
gas-station 3 2
hand-of-straights 4
merge-triplets-to-form-target-triplet 2
partition-labels 1
valid-parenthesis-string 6
insert-interval 1 3
merge-intervals 1
non-overlapping-intervals 5 6
meeting-rooms 2
meeting-rooms-ii 3
minimum-interval-to-include-each-query 3
single-number 4
number-of-1-bits 3 4
counting-bits 4 5
reverse-bits 3
missing-number 3 4
sum-of-two-integers 3
reverse-integer 3
rotate-image 3 2
spiral-matrix 3 2
set-matrix-zeroes 3
happy-number 2 3
plus-one 2
powx-n 3
multiply-strings 2
detect-squares 2
"""


# Confirmed correspondences between the published walkthrough's Python and the selected
# editorial algorithm. Leave an unconfirmed or different walkthrough on the Video tab.
VIDEO_METHOD = {
    "contains-duplicate": 3, "valid-anagram": 2, "two-sum": 4, "top-k-frequent-elements": 3,
    "encode-and-decode-strings": 2, "product-of-array-except-self": 4, "valid-sudoku": 2,
    "two-sum-ii-input-array-is-sorted": 4, "3sum": 3, "container-with-most-water": 2,
    "trapping-rain-water": 4, "permutation-in-string": 3, "minimum-window-substring": 2,
    "sliding-window-maximum": 5, "binary-search": 2, "search-a-2d-matrix": 3,
    "koko-eating-bananas": 2, "search-in-rotated-sorted-array": 4, "time-based-key-value-store": 3,
    "reverse-linked-list": 2, "merge-two-sorted-lists": 2, "linked-list-cycle": 2, "reorder-list": 3,
    "remove-nth-node-from-end-of-list": 4, "add-two-numbers": 2, "find-the-duplicate-number": 7,
    "reverse-nodes-in-k-group": 2, "valid-brackets": 2, "evaluate-reverse-polish-notation": 4,
    "invert-tree": 2, "diameter-of-binary-tree": 2, "balanced-binary-tree": 2, "same-tree": 1,
    "lowest-common-ancestor-of-a-binary-search-tree": 2, "binary-tree-level-order-traversal": 2,
    "binary-tree-right-side-view": 2, "count-good-nodes-in-binary-tree": 1,
    "validate-binary-search-tree": 2, "kth-smallest-element-in-a-bst": 4, "binary-tree-maximum-path-sum": 2,
    "serialize-and-deserialize-binary-tree": 1, "implement-trie-prefix-tree": 1,
    "design-add-and-search-words-data-structure": 2, "word-search-ii": 3,
    "subsets": 1, "generate-parentheses": 2, "palindrome-partitioning": 1, "kth-largest-element-in-a-stream": 2,
    "find-median-from-data-stream": 2, "number-of-islands": 2, "max-area-of-island": 1,
    "clone-graph": 1, "walls-and-gates": 3, "rotting-oranges": 1, "pacific-atlantic-water-flow": 2,
    "surrounded-regions": 1, "course-schedule": 1, "course-schedule-ii": 1, "graph-valid-tree": 1,
    "network-delay-time": 5, "alien-dictionary": 1, "cheapest-flights-within-k-stops": 2,
    "house-robber": 4, "coin-change": 3, "longest-increasing-path-in-a-matrix": 2,
    "burst-balloons": 3, "jump-game": 4, "jump-game-ii": 4, "gas-station": 2,
    "partition-labels": 1, "insert-interval": 1, "minimum-interval-to-include-each-query": 3,
    "single-number": 4, "number-of-1-bits": 3, "missing-number": 4, "reverse-integer": 3,
    "rotate-image": 2, "spiral-matrix": 2, "set-matrix-zeroes": 3, "happy-number": 2, "multiply-strings": 2,
}


def section_text(body, title):
    part = re.search(rf"^### {title}\s*\n(.*?)(?=^### |^## |^::|^---|\Z)", body, re.M | re.S)
    return part[1].strip().replace("$", "") if part else ""


def build(archive):
    # Read regular source files as data; never extract paths or execute downloaded code.
    files = {m.name.split("/", 1)[1]: archive.extractfile(m).read()
             for m in archive if m.isfile() and "/" in m.name}
    sites = {row.get("video"): row for row in json.loads(files[".problemSiteData.json"])}
    picks = {slug: list(map(int, ids)) for slug, *ids in (line.split() for line in PICKS.strip().splitlines())}
    catalog = json.loads((ROOT / "catalog/neetcode150.json").read_text())["problems"]
    if set(picks) != {row["slug"] for row in catalog}:
        raise ValueError("Every curriculum exercise needs reviewed selections.")
    records = {}
    for row in catalog:
        slug = row["slug"]
        pack = json.loads((ROOT / "catalog/neetcode-references" / (slug + ".json")).read_text())
        article = pack["source"].removeprefix(SOURCE)
        video_id = pack["video"].split("watch?v=")[1]
        companion = "python/" + sites[video_id]["code"] + ".py"
        video_code = files[companion].decode()
        source = SOURCE + companion
        note = ""
        if slug == "graph-valid-tree":
            video_code = "\n".join(video_code.splitlines()[:31])
            source += "#L1-L31"
        if slug == "number-of-islands":
            # Upstream labels the BFS version from the video and indents lines 60-83 one space too far.
            lines = video_code.splitlines()
            video_code = "\n".join(lines[49:59] + [line[1:] for line in lines[59:83]])
            source += "#L50-L83"
            note = "Indentation corrected in the published BFS snippet."
        video_code = video_code.strip()
        compile(video_code, companion, "exec")
        sections = re.split(r"^## (\d+)\. ([^\n]+)\n", files[article].decode(), flags=re.M)
        methods = []
        for number in picks[slug]:
            at = 1 + 3 * (number - 1)
            num, title, body = sections[at:at + 3]
            if int(num) != number:
                raise ValueError(f"{slug}: missing editorial method {number}")
            implementation = body.partition("::tabs-start")[-1].partition("::tabs-end")[0]
            code = {lang: block.rstrip() for lang, block in re.findall(r"^```(\w+)[ \t]*\n(.*?)^```", implementation, re.M | re.S)
                    if lang in LANGUAGES}
            adaptation = ""
            if slug == "merge-intervals":
                # The local exercise explicitly allows the empty list.
                for lang, text in code.items():
                    if lang == "python":
                        match = re.search(r"(?m)^( +)intervals.sort", text)
                        indent = match[1]
                        code[lang] = text[:match.start()] + indent + "if not intervals:\n" + indent + "    return []\n" + text[match.start():]
                    else:
                        lines = text.splitlines(keepends=True)
                        at = next(i for i, line in enumerate(lines) if re.search(r"intervals\.sort|Arrays\.sort|Collections\.sort", line))
                        indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
                        guard = "if (intervals.length == 0) return new int[0][];" if lang == "java" else "if (intervals.length === 0) return [];"
                        lines.insert(at, indent + guard + "\n")
                        code[lang] = "".join(lines)
                adaptation = "Includes the empty-input case accepted by the local judge."
            compile(code["python"], f"{slug} / {title}", "exec")
            complexity = section_text(body, "Time & Space Complexity")
            idea = section_text(body, "Intuition")
            if not complexity:
                raise ValueError(f"{slug}: missing complexity for method {number}")
            anchor = re.sub(r"[^\w -]", "", f"{number} {title}".lower()).replace(" ", "-")
            methods.append({"name": title, "idea": idea, "complexity": complexity,
                            "walkthrough": VIDEO_METHOD.get(slug) == number, "adaptation": adaptation,
                            "source": pack["source"] + "#" + anchor, "code": code})
        records[slug] = {"walkthrough": {"video": pack["video"], "source": source, "note": note, "python": video_code},
                         "methods": methods}
    destination = ROOT / "catalog/solutions"
    destination.mkdir(exist_ok=True)
    for slug, value in records.items():
        path = destination / (slug + ".json")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(path)
    print(f"Saved {len(records)} verified video mappings and {sum(len(v['methods']) for v in records.values())} editorial selections.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use an existing archive of the pinned release.")
    args = parser.parse_args()
    if args.archive:
        with tarfile.open(args.archive) as archive:
            build(archive)
    else:
        with urlopen(f"https://codeload.github.com/neetcode-gh/leetcode/tar.gz/{REV}", timeout=60) as response:
            with tarfile.open(fileobj=io.BytesIO(response.read())) as archive:
                build(archive)
