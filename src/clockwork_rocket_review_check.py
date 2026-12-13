#!/usr/bin/env python3
"""Validate one chapter's reviewed intonation ranges. No network or writes."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clockwork_rocket_elevenlabs as cr

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / 'books/clockwork-rocket-elevenlabs-v2EL/chapters'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--chapter', type=int, required=True)
    parser.add_argument('--ranges', type=Path, required=True)
    args = parser.parse_args()
    script = json.loads((SCRIPTS / f'ch{args.chapter:02}' / 'script.json').read_text(encoding='utf-8'))
    roles = [s['role'] for s in script['segments']]
    review = json.loads(args.ranges.read_text(encoding='utf-8'))
    if int(review.get('chapter', 0)) != args.chapter:
        raise SystemExit(f'FAIL: chapter mismatch in {args.ranges}')
    tags, directions = cr.expand_review(review, roles)
    print(f'PASS: ch{args.chapter:02}, {len(review["ranges"])} ranges, '
          f'{len(tags)} phrases covered')


if __name__ == '__main__':
    main()
