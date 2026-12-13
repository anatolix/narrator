#!/usr/bin/env python3
"""Fine Structure v13EL per-chapter audio synthesis/assembly, local job directory."""
import argparse, hashlib, json, sys, time, subprocess, wave
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / 'plan.json').read_text())
MODEL = PLAN['model_id']; LANG = PLAN['language_code']; FMT = PLAN['output_format']
SETTINGS = PLAN['voice_settings']


def write(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd):
    return subprocess.check_output(cmd, stderr=subprocess.STDOUT)


def silent(c):
    return c['spoken_text'].strip() == '[]'


def guard():
    assert PLAN['chapter'] in range(1, 43)
    s = json.loads((ROOT / 'source-script.json').read_text())
    assert s['chapter'] == PLAN['chapter']
    assert sha(ROOT / 'source-script.json') == PLAN['source_script_sha256']
    assert sha(ROOT / 'human.md') == PLAN['human_sha256']
    assert sha(ROOT / 'cast.json') == PLAN['cast_sha256']
    flat = [x for c in PLAN['chunks'] for x in c['segment_ids']]
    assert flat == [x['id'] for x in s['segments']]
    cast = json.loads((ROOT / 'cast.json').read_text())
    for c in PLAN['chunks']:
        rows = [r for r in s['segments'] if r['id'] in c['segment_ids']]
        assert all(r['role'] == c['role'] and r['source_block'] == c['source_block'] for r in rows)
        assert c['text'] == ' '.join(r['text'] for r in rows)
        assert c['spoken_text'] == ' '.join(r['spoken_text'] for r in rows)
        assert c['gap_after'] == rows[-1]['gap_after'] and all(r['gap_after'] == 0 for r in rows[:-1])
        if not silent(c):
            assert c['voice_id'] == cast['roles'][c['role']]['voice_id']
    return s


def payload(c):
    return {'text': c['text'], 'voice_id': c['voice_id'], 'model_id': MODEL,
            'language_code': LANG, 'voice_settings': SETTINGS, 'output_format': FMT}


def entry(c):
    p = payload(c)
    k = hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return p, ROOT / 'cache' / f'{k}.mp3', ROOT / 'cache' / f'{k}.json'


def valid(c):
    if silent(c):
        return True
    p, a, r = entry(c)
    if not a.exists() or not r.exists():
        return False
    d = json.loads(r.read_text())
    return d.get('payload') == p and d.get('sha256') == sha(a)


def quota(session):
    r = session.get('https://api.elevenlabs.io/v1/user/subscription', timeout=40)
    r.raise_for_status()
    return r.json()


def synthesize(allow):
    assert allow, '--allow-synthesis required'
    guard()
    key = sys.stdin.read().strip()
    assert key
    ses = requests.Session(); ses.headers['xi-api-key'] = key
    q = quota(ses); remaining = q['character_limit'] - q['character_count']
    missing = [c for c in PLAN['chunks'] if not silent(c) and not valid(c)]
    cost = sum(len(c['text']) for c in missing)
    assert cost <= remaining, f'insufficient credits: need {cost}, have {remaining}'
    write(ROOT / 'quota-before.json', {k: q[k] for k in ('tier', 'character_count', 'character_limit')})
    receipt = {'chapter': PLAN['chapter'], 'status': 'running', 'new_requests': [],
               'reused_chunks': [c['id'] for c in PLAN['chunks'] if silent(c) or valid(c)], 'started': time.time()}
    write(ROOT / 'synthesis-receipt.json', receipt)
    for c in missing:
        p, a, m = entry(c); a.parent.mkdir(parents=True, exist_ok=True)
        body = {k: v for k, v in p.items() if k not in ('voice_id', 'output_format')}
        r = ses.post('https://api.elevenlabs.io/v1/text-to-speech/' + c['voice_id'],
                     params={'output_format': FMT}, json=body, timeout=(30, 240))
        if r.status_code != 200:
            raise RuntimeError(f'TTS failed chunk {c["id"]}: HTTP {r.status_code} {r.text[:300]}')
        if len(r.content) < 1000 or 'audio' not in r.headers.get('Content-Type', ''):
            raise RuntimeError(f'not audio chunk {c["id"]}')
        tmp = a.with_suffix('.tmp.mp3'); tmp.write_bytes(r.content)
        info = json.loads(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(tmp)]))
        dur = float(info['format']['duration'])
        tmp.replace(a)
        write(m, {'payload': p, 'sha256': sha(a), 'bytes': a.stat().st_size, 'duration': dur,
                  'request_id': r.headers.get('request-id'), 'character_cost': r.headers.get('character-cost'),
                  'created': time.time()})
        receipt['new_requests'].append(c['id']); write(ROOT / 'synthesis-receipt.json', receipt)
        print('synthesized', c['id'], c['segment_ids'][0], c['segment_ids'][-1], round(dur, 2), flush=True)
    assert all(silent(c) or valid(c) for c in PLAN['chunks'])
    receipt.update(status='complete', finished=time.time(), chunks=len(PLAN['chunks']))
    write(ROOT / 'synthesis-receipt.json', receipt)
    q = quota(ses)
    write(ROOT / 'quota-after.json', {k: q[k] for k in ('tier', 'character_count', 'character_limit')})
    print('SYNTHESIS COMPLETE', flush=True)


def assemble():
    guard()
    assert all(silent(c) or valid(c) for c in PLAN['chunks'])
    rate = 44100
    timeline = []; frames = 0
    wav = ROOT / 'joined.wav'
    with wave.open(str(wav), 'wb') as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(rate)
        for c in PLAN['chunks']:
            if silent(c):
                pcm = b''
            else:
                _, a, _ = entry(c)
                pcm = run(['ffmpeg', '-v', 'error', '-i', str(a), '-f', 's16le', '-ac', '1', '-ar', str(rate), '-'])
            count = len(pcm) // 2
            gap = round(rate * c['gap_after'])
            timeline.append({**c, 'start': frames / rate, 'duration': count / rate,
                             'gap_frames': gap, 'audio_sha256': None if silent(c) else sha(a)})
            out.writeframes(pcm)
            out.writeframes(b'\0\0' * gap)
            frames += count + gap
    output = ROOT / PLAN['output_name']
    run(['ffmpeg', '-v', 'error', '-y', '-i', str(wav), '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
         '-ar', '44100', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '192k',
         '-metadata', 'title=' + PLAN['title'], '-metadata', 'artist=Сэм Хьюз (qntm)',
         '-metadata', 'album=Тонкая структура — v13EL', str(output)])
    run(['ffmpeg', '-v', 'error', '-i', str(output), '-f', 'null', '-'])
    info = json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(output)]))
    dur = float(info['format']['duration'])
    assert abs(dur - frames / rate) < 0.15, (dur, frames / rate)
    write(ROOT / 'timeline.json', timeline)
    write(ROOT / 'ffprobe.json', info)
    receipt = {'chapter': PLAN['chapter'], 'status': 'technical_qc_pass', 'file': output.name,
               'sha256': sha(output), 'bytes': output.stat().st_size, 'duration': dur,
               'pcm_duration': frames / rate, 'chunks': len(timeline),
               'phrases': sum(len(c['segment_ids']) for c in timeline),
               'source_script_sha256': PLAN['source_script_sha256'],
               'decode': 'PASS', 'synthesis': 'v13EL local cache', 'full_human_listening': False}
    write(ROOT / 'audio-receipt.json', receipt)
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    wav.unlink(missing_ok=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('stage', choices=['check', 'synthesize', 'assemble'])
    p.add_argument('--allow-synthesis', action='store_true'); a = p.parse_args()
    if a.stage == 'check':
        guard(); print('PLAN OK', PLAN['chapter'], len(PLAN['chunks']), 'chunks')
    elif a.stage == 'synthesize':
        synthesize(a.allow_synthesis)
    else:
        assemble()
