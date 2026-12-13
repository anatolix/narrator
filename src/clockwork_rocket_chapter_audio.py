#!/usr/bin/env python3
"""Clockwork Rocket v2EL chapter audio: cache-first ElevenLabs synthesis and assembly.

check      - show chunks, characters, quota and cache state (no paid calls)
synthesize - fill cache misses; requires --allow-synthesis
assemble   - concatenate cached chunks, master MP3, write SRT
upload     - create the Disk folder and upload MP3/SRT
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

REPO = Path('/home/deepseek/deepseek/work/narrator')
PROJECT = REPO / 'books/clockwork-rocket-elevenlabs-v2EL'
ART = Path('/home/deepseek/deepseek/work/art/clockwork-rocket-elevenlabs/v2EL')
KEY_FILE = Path('/home/deepseek/deepseek/.secrets/elevenlabs_api_key')
DISK_FOLDER = 'disk:/Juno/clockwork rocket v2EL'
YADISK = '/home/deepseek/deepseek/bin/yadisk'

MODEL = 'eleven_v4'
LANG = 'ru'
OUTPUT_FORMAT = 'mp3_44100_128'
VOICE_SETTINGS = {'stability': 0.5, 'similarity_boost': 0.75}
MAX_CHARS = 1600
GAP = 0.5


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def load_chapter(chapter: int):
    script = read_json(PROJECT / 'chapters' / f'ch{chapter:02}' / 'script.json')
    cast = read_json(PROJECT / 'cast.json')
    return script, cast


def make_chunks(script: dict):
    segments = script['segments']
    chunks = []
    current = []
    current_chars = 0
    block = None

    def flush(is_block_end: bool):
        nonlocal current, current_chars
        if not current:
            return
        text = ' '.join(s['text'] for s in current)
        role = current[0]['role']
        chunks.append({
            'id': len(chunks) + 1,
            'role': role,
            'text': text,
            'segment_ids': [s['id'] for s in current],
            'gap_after': current[-1]['gap_after'] if is_block_end else 0.0,
            'characters': len(text),
        })
        current = []
        current_chars = 0

    for seg in segments:
        if block is not None and seg['source_block'] != block:
            flush(True)
        if current and current_chars + len(seg['text']) + 1 > MAX_CHARS:
            flush(False)
        current.append(seg)
        current_chars += len(seg['text']) + 1
        block = seg['source_block']
    flush(True)
    return chunks


def payload_for(chunk: dict, voice_id: str):
    return {
        'text': chunk['text'],
        'voice_id': voice_id,
        'model_id': MODEL,
        'language_code': LANG,
        'voice_settings': VOICE_SETTINGS,
        'output_format': OUTPUT_FORMAT,
    }


def chunk_key(payload: dict) -> str:
    return sha_bytes(canonical(payload))


def cache_paths(job: Path, key: str):
    return job / 'cache' / key[:2] / f'{key}.mp3', job / 'cache' / key[:2] / f'{key}.json'


def valid_cache(job: Path, key: str, payload: dict) -> bool:
    audio, receipt = cache_paths(job, key)
    try:
        data = read_json(receipt)
        return (data.get('key') == key and data.get('payload') == payload
                and audio.is_file() and audio.stat().st_size > 0
                and data.get('audio_sha256') == sha_file(audio))
    except (OSError, ValueError):
        return False


def quota(session: requests.Session):
    for attempt in range(5):
        try:
            r = session.get('https://api.elevenlabs.io/v1/user/subscription', timeout=40,
                            allow_redirects=False)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            if attempt == 4:
                raise
        else:
            if r.status_code == 200:
                data = r.json()
                return {
                    'tier': data.get('tier'),
                    'character_count': data.get('character_count'),
                    'character_limit': data.get('character_limit'),
                    'remaining': data.get('character_limit', 0) - data.get('character_count', 0),
                }
            if not 500 <= r.status_code < 600:
                raise RuntimeError(f'quota GET HTTP {r.status_code}: {r.text[:200]}')
        time.sleep(2 ** (attempt + 1))
    raise RuntimeError('quota GET exhausted')


def build_plan(chapter: int):
    script, cast = load_chapter(chapter)
    chunks = make_chunks(script)
    missing = 0
    missing_chars = 0
    for chunk in chunks:
        voice = cast[chunk['role']]['voice_id']
        payload = payload_for(chunk, voice)
        key = chunk_key(payload)
        chunk['voice_id'] = voice
        chunk['key'] = key
        chunk['cached'] = valid_cache(ART / f'ch{chapter:02}', key, payload)
        if not chunk['cached']:
            missing += 1
            missing_chars += len(chunk['text'])
    plan = {
        'chapter': chapter,
        'source_sha256': script['source']['sha256'],
        'model_id': MODEL,
        'language_code': LANG,
        'output_format': OUTPUT_FORMAT,
        'voice_settings': VOICE_SETTINGS,
        'chunks': len(chunks),
        'characters': sum(c['characters'] for c in chunks),
        'missing_chunks': missing,
        'missing_characters': missing_chars,
    }
    (ART / f'ch{chapter:02}').mkdir(parents=True, exist_ok=True)
    write_json(ART / f'ch{chapter:02}' / 'plan.json', plan)
    write_json(ART / f'ch{chapter:02}' / 'chunks.json', chunks)
    return plan, chunks, cast


def check(chapter: int):
    plan, chunks, _ = build_plan(chapter)
    key = KEY_FILE.read_text().strip()
    session = requests.Session()
    session.headers['xi-api-key'] = key
    q = quota(session)
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    print(json.dumps(q, ensure_ascii=False))
    if q['remaining'] < plan['missing_characters'] + 1000:
        raise SystemExit('NOT ENOUGH CREDITS for missing chunks')


def synthesize(chapter: int, allow: bool):
    if not allow:
        raise SystemExit('--allow-synthesis is required')
    plan, chunks, cast = build_plan(chapter)
    job = ART / f'ch{chapter:02}'
    session = requests.Session()
    session.headers['xi-api-key'] = KEY_FILE.read_text().strip()
    q = quota(session)
    print('quota before:', q, flush=True)
    if q['remaining'] < plan['missing_characters'] + 1000:
        raise SystemExit('CREDIT_STOP: not enough characters')
    pending = job / 'pending-request.json'
    done = 0
    for chunk in chunks:
        if chunk['cached']:
            continue
        payload = payload_for(chunk, chunk['voice_id'])
        audio, receipt = cache_paths(job, chunk['key'])
        audio.parent.mkdir(parents=True, exist_ok=True)
        body = {k: v for k, v in payload.items() if k not in ('voice_id', 'output_format')}
        write_json(pending, {'chunk': chunk['id'], 'key': chunk['key'], 'started': time.time()})
        last_error = None
        for attempt in range(6):
            try:
                r = session.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{chunk['voice_id']}",
                    params={'output_format': OUTPUT_FORMAT}, json=body,
                    timeout=(30, 240), allow_redirects=False,
                )
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
                last_error = exc
                raise SystemExit(f'UNCERTAIN PAID REQUEST at chunk {chunk["id"]}: {exc}; '
                                 'inspect pending-request.json and ElevenLabs history')
            if r.status_code == 429:
                time.sleep(min(30, 2 ** (attempt + 1)))
                continue
            if r.status_code != 200:
                raise SystemExit(f'TTS HTTP {r.status_code} at chunk {chunk["id"]}: {r.text[:300]}')
            break
        else:
            raise SystemExit(f'rate limit exhausted at chunk {chunk["id"]}: {last_error}')
        raw = r.content
        if len(raw) < 1000 or 'audio' not in r.headers.get('Content-Type', ''):
            raise SystemExit(f'not audio at chunk {chunk["id"]}')
        tmp = job / 'tmp.mp3'
        tmp.write_bytes(raw)
        info = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                               '-of', 'json', str(tmp)], capture_output=True, text=True)
        duration = float(json.loads(info.stdout)['format']['duration'])
        tmp.replace(audio)
        write_json(receipt, {
            'key': chunk['key'], 'payload': payload, 'audio_sha256': sha_file(audio),
            'bytes': audio.stat().st_size, 'duration': duration,
            'request_id': r.headers.get('request-id'),
            'character_cost': r.headers.get('character-cost'),
            'created': time.time(),
        })
        pending.unlink(missing_ok=True)
        done += 1
        if done % 10 == 0:
            q = quota(session)
            print(f'synthesized {done}/{plan["missing_chunks"]} chunks; remaining {q["remaining"]}', flush=True)
    print('SYNTHESIS COMPLETE', done, 'new chunks', flush=True)


def decode_frames(mp3: Path):
    return subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp3), '-f', 's16le',
                           '-ac', '1', '-ar', '44100', '-'], capture_output=True, check=True).stdout


def srt_time(seconds: float):
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'


def wrap(text: str, limit: int = 45):
    words = text.split()
    lines, line = [], ''
    for word in words:
        if len(line) + len(word) + 1 > limit and line:
            lines.append(line)
            line = word
        else:
            line = f'{line} {word}'.strip()
    if line:
        lines.append(line)
    return '\n'.join(lines)


def assemble(chapter: int):
    plan, chunks, cast = build_plan(chapter)
    job = ART / f'ch{chapter:02}'
    if plan['missing_chunks']:
        raise SystemExit(f'{plan["missing_chunks"]} chunks missing; synthesize first')
    pcm_parts = []
    cursor = 0.0
    cues = []
    script = read_json(PROJECT / 'chapters' / f'ch{chapter:02}' / 'script.json')
    seg_by_id = {s['id']: s for s in script['segments']}
    for chunk in chunks:
        audio, _ = cache_paths(job, chunk['key'])
        pcm = decode_frames(audio)
        duration = len(pcm) / 2 / 44100
        pcm_parts.append(pcm)
        gap = float(chunk['gap_after'])
        if gap > 0:
            pcm_parts.append(b'\0\0' * int(round(44100 * gap)))
        # estimated phrase timings inside the chunk
        total_chars = sum(max(1, len(seg_by_id[i]['spoken_text'])) for i in chunk['segment_ids'])
        local = cursor
        for i in chunk['segment_ids']:
            seg = seg_by_id[i]
            share = max(1, len(seg['spoken_text'])) / total_chars
            seg_dur = duration * share
            cues.append((local, local + seg_dur, seg['spoken_text']))
            local += seg_dur
        cursor += duration + gap
    joined = job / 'joined.pcm'
    joined.write_bytes(b''.join(pcm_parts))
    output = job / f'clockwork-rocket-v2EL-ch{chapter:02}.mp3'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', '44100', '-ac', '1',
                    '-i', str(joined), '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
                    '-ar', '44100', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '192k',
                    '-metadata', f'title=Заводная ракета — часть {chapter}',
                    '-metadata', 'artist=Грег Иган', str(output)], check=True)
    srt = job / f'clockwork-rocket-v2EL-ch{chapter:02}.srt'
    lines = []
    for n, (start, end, text) in enumerate(cues, 1):
        clean = re.sub(r'\[[^\]]+\]\s*', '', text)
        clean = clean.replace('\u0301', '')
        lines.extend([str(n), f'{srt_time(start)} --> {srt_time(end)}', wrap(clean), ''])
    srt.write_text('\n'.join(lines), encoding='utf-8')
    info = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size',
                           '-of', 'json', str(output)], capture_output=True, text=True, check=True)
    meta = json.loads(info.stdout)['format']
    write_json(job / 'audio-receipt.json', {
        'chapter': chapter, 'file': output.name, 'sha256': sha_file(output),
        'bytes': int(meta['size']), 'duration': float(meta['duration']),
        'chunks': len(chunks), 'phrases': len(cues), 'srt': srt.name,
    })
    print(json.dumps({'file': str(output), 'duration': float(meta['duration']),
                      'bytes': int(meta['size']), 'chunks': len(chunks)}, ensure_ascii=False))


def record(chapter: int):
    job = ART / f'ch{chapter:02}'
    receipt = read_json(job / 'audio-receipt.json')
    base = PROJECT
    prod_path = base / 'production.json'
    prod = read_json(prod_path)
    prod[f'chapter_{chapter:02}'] = {
        'status': 'SYNTHESIZED_AND_DELIVERED',
        'model_id': MODEL,
        'language_code': LANG,
        'output_format': OUTPUT_FORMAT,
        'chunks': receipt['chunks'],
        'characters': receipt['phrases'] and sum(len(s['text']) + 1 for s in read_json(
            base / 'chapters' / f'ch{chapter:02}' / 'script.json')['segments']),
        'duration_seconds': receipt['duration'],
        'bytes': receipt['bytes'],
        'sha256': receipt['sha256'],
        'srt_cues': receipt['phrases'],
        'disk_folder': DISK_FOLDER,
        'disk_mp3': f'{DISK_FOLDER}/{receipt["file"]}',
        'disk_srt': f'{DISK_FOLDER}/{receipt["srt"]}',
    }
    prod['other_chapters'] = 'chapters not listed above are scripts and intonation only'
    write_json(prod_path, prod)
    script_path = base / 'chapters' / f'ch{chapter:02}' / 'script.json'
    script = read_json(script_path)
    script['synthesis_status'] = f'SYNTHESIZED_CHAPTER_{chapter:02}'
    script['audio_receipt'] = {
        'file': receipt['file'], 'duration_seconds': receipt['duration'],
        'bytes': receipt['bytes'], 'sha256': receipt['sha256'],
        'chunks': receipt['chunks'], 'srt_cues': receipt['phrases'],
        'disk_path': f'{DISK_FOLDER}/{receipt["file"]}',
    }
    write_json(script_path, script)
    print(f'recorded chapter {chapter:02}')


def upload(chapter: int):
    job = ART / f'ch{chapter:02}'
    mp3 = job / f'clockwork-rocket-v2EL-ch{chapter:02}.mp3'
    srt = job / f'clockwork-rocket-v2EL-ch{chapter:02}.srt'
    for path in (mp3, srt):
        if not path.is_file():
            raise SystemExit(f'missing {path}')
    subprocess.run([YADISK, 'mkdir', DISK_FOLDER], check=False)
    for path in (mp3, srt):
        subprocess.run([YADISK, 'put', str(path), f'{DISK_FOLDER}/{path.name}'], check=True)
    print(f'uploaded to {DISK_FOLDER}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['check', 'synthesize', 'assemble', 'upload', 'record'])
    parser.add_argument('--chapter', type=int, required=True)
    parser.add_argument('--allow-synthesis', action='store_true')
    args = parser.parse_args()
    if args.stage == 'check':
        check(args.chapter)
    elif args.stage == 'synthesize':
        synthesize(args.chapter, args.allow_synthesis)
    elif args.stage == 'assemble':
        assemble(args.chapter)
    elif args.stage == 'record':
        record(args.chapter)
    else:
        upload(args.chapter)
