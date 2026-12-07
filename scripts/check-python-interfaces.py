"""Run a bundled reference implementation for each native Python interface.

Uses a disposable workspace and every visible and internal fixture. Optional slug
arguments restrict the audit without touching any learner solution files.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from study import judge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slugs', nargs='*')
    args = parser.parse_args()
    slugs = args.slugs or list(judge.curriculum(ROOT))
    failed = []
    count = 0
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for slug in slugs:
            spec = judge.get_problem(ROOT, slug)
            if 'python_interface' not in spec:
                raise ValueError(f'{slug}: run match-python-interfaces.py --write first')
            judge.create_problem(root, spec)
            shutil.copy2(ROOT / 'problems' / slug / 'checks.json', root / 'problems' / slug / 'checks.json')
            # The Solutions shelf selects efficient upstream approaches. A naive
            # exponential reference can exceed the judge's five-second limit.
            selected = json.loads((ROOT / 'catalog/solutions' / (slug + '.json')).read_text())
            source = selected['methods'][0]['code']['python']
            judge.solution_path(root, slug, 'python').write_text(source)
            result = judge.run_problem(root, slug, 'python')
            count += len(result['results'])
            if result['passed']:
                print(f'PASS {slug}: {len(result["results"])} cases', flush=True)
            else:
                failed.append(slug)
                print(f'FAIL {slug}: ' + json.dumps(result), flush=True)
    print(f'{len(slugs) - len(failed)}/{len(slugs)} interfaces passed; {count} cases checked.', flush=True)
    return bool(failed)


if __name__ == '__main__':
    raise SystemExit(main())
