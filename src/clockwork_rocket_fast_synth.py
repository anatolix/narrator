#!/usr/bin/env python3
"""Fast cache-first synthesis for one Clockwork Rocket chapter (parallel workers).

Uses the same cache keys and receipts as clockwork_rocket_chapter_audio.py.
No automatic retry after an ambiguous timeout; 429 is retried safely.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clockwork_rocket_chapter_audio as cr


def one_chunk(chunk: dict, job: Path, api_key: str, counter: dict, lock: threading.Lock):
    session = requests.Session()
    session.headers['xi-api-key'] = api_key
    payload = cr.payload_for(chunk, chunk['voice_id'])
    audio, receipt = cr.cache_paths(job, chunk['key'])
    audio.parent.mkdir(parents=True, exist_ok=True)
    body = {k: v for k, v in payload.items() if k not in ('voice_id', 'output_format')}
    pending = job / f'pending-{chunk["id"]}.json'
    cr.write_json(pending, {'chunk': chunk['id'], 'key': chunk['key'], 'started': time.time()})
    for attempt in range(6):
        try:
            r = session.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{chunk['voice_id']}",
                params={'output_format': cr.OUTPUT_FORMAT}, json=body,
                timeout=(30, 240), allow_redirects=False,
            )
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            raise RuntimeError(f'UNCERTAIN PAID REQUEST chunk {chunk["id"]}: {exc}') from exc
        if r.status_code == 429:
            time.sleep(min(30, 2 ** (attempt + 1)))
            continue
        if r.status_code != 200:
            raise RuntimeError(f'TTS HTTP {r.status_code} chunk {chunk["id"]}: {r.text[:300]}')
        break
    else:
        raise RuntimeError(f'rate limit exhausted chunk {chunk["id"]}')
    raw = r.content
    if len(raw) < 1000 or 'audio' not in r.headers.get('Content-Type', ''):
        raise RuntimeError(f'not audio chunk {chunk["id"]}')
    tmp = job / f'tmp-{chunk["id"]}.mp3'
    tmp.write_bytes(raw)
    info = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                           '-of', 'json', str(tmp)], capture_output=True, text=True, check=True)
    duration = float(json.loads(info.stdout)['format']['duration'])
    tmp.replace(audio)
    cr.write_json(receipt, {
        'key': chunk['key'], 'payload': payload, 'audio_sha256': cr.sha_file(audio),
        'bytes': audio.stat().st_size, 'duration': duration,
        'request_id': r.headers.get('request-id'),
        'character_cost': r.headers.get('character-cost'),
        'created': time.time(),
    })
    pending.unlink(missing_ok=True)
    with lock:
        counter['done'] += 1
        done = counter['done']
    if done % 10 == 0:
        print(f'synthesized {done}/{counter["total"]}', flush=True)
    return chunk['id']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--chapter', type=int, required=True)
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--allow-synthesis', action='store_true')
    args = parser.parse_args()
    if not args.allow_synthesis:
        raise SystemExit('--allow-synthesis is required')
    plan, chunks, cast = cr.build_plan(args.chapter)
    job = cr.ART / f'ch{args.chapter:02}'
    missing = [c for c in chunks if not c['cached']]
    print(f'chapter {args.chapter}: {len(missing)} missing of {len(chunks)}; '
          f'{sum(c["characters"] for c in missing)} chars', flush=True)
    if not missing:
        print('nothing to synthesize')
        return
    api_key = cr.KEY_FILE.read_text().strip()
    session = requests.Session()
    session.headers['xi-api-key'] = api_key
    q = cr.quota(session)
    print('quota before:', q, flush=True)
    if q['remaining'] < sum(c['characters'] for c in missing) + 1000:
        raise SystemExit('CREDIT_STOP: not enough characters')
    counter = {'done': 0, 'total': len(missing)}
    lock = threading.Lock()
    errors = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(one_chunk, c, job, api_key, counter, lock): c for c in missing}
        for fut in as_completed(futures):
            try:
                fut.result()
            except Exception as exc:
                errors.append(str(exc))
    if errors:
        print('ERRORS:', errors[:5], flush=True)
        raise SystemExit(1)
    print('SYNTHESIS COMPLETE', len(missing), 'chunks', flush=True)


if __name__ == '__main__':
    main()
