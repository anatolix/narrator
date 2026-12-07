#!/usr/bin/env python3
import json, pathlib, subprocess, time, sys, os
import requests

ROOT = pathlib.Path('/home/deepseek/deepseek/work/vk-upload')
TOKEN_FILE = pathlib.Path('/home/deepseek/deepseek/.secrets/vk_user_token')
TOKEN = TOKEN_FILE.read_text().strip()
G = 241955746
ALBUM = 2
PLAYLIST = 'https://vkvideo.ru/playlist/-241955746_2'
PROD = json.loads(pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v2EL/video-production.json').read_text())
VIDEOS = {v['chapter']: v for v in PROD['videos']}
AUDIO = json.loads(pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v2EL/production.json').read_text())
DURATIONS = {ch: AUDIO['chapter_%02d' % ch]['duration_seconds'] for ch in range(1, 25)}
STATE_PATH = ROOT / 'state.json'
STATE = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {'chapters': {}}


def save_state():
    tmp = STATE_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(STATE, ensure_ascii=False, indent=2))
    os.replace(tmp, STATE_PATH)


def api(method, **params):
    for attempt in range(4):
        r = requests.post('https://api.vk.com/method/' + method,
                          data={**params, 'access_token': TOKEN, 'v': '5.199'}, timeout=90)
        try:
            d = r.json()
        except ValueError:
            if attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError('non-json VK response: HTTP %s %r' % (r.status_code, r.text[:200]))
        if 'error' in d:
            code = d['error'].get('error_code')
            if code in (6, 10) and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError('VK %s error %s: %s' % (method, code, d['error'].get('error_msg')))
        return d['response']
    raise RuntimeError('VK retry exhausted')


def title(ch):
    return 'Заводная ракета — глава %02d/24 | Грег Иган (Clockwork Rocket, Greg Egan)' % ch


def description(ch):
    return '''«Заводная ракета» (The Clockwork Rocket) Грега Игана. Глава %d из 24.

Любительская некоммерческая AI-адаптация: 24 главы, 16 ч 47 мин, 183 иллюстрации, встроенные русские субтитры.
Озвучка: ElevenLabs eleven_v4 по ролям; иллюстрации и монтаж — ИИ-пайплайн.
Плейлист: %s
Исходники: https://github.com/anatolix/narrator
Оригинал: Greg Egan, The Clockwork Rocket (2011). Права на текст принадлежат автору и переводчику.''' % (ch, PLAYLIST)


def album_items():
    out = []
    for offset in range(0, 200, 100):
        d = api('video.get', owner_id=-G, album_id=ALBUM, count=100, offset=offset)
        out += d['items']
        if len(out) >= d.get('count', 0):
            break
    return out


def ready(v, ch):
    return (v.get('owner_id') == -G and v.get('title') == title(ch)
            and not v.get('processing') and v.get('duration', 0) > 0
            and abs(v.get('duration', 0) - DURATIONS[ch]) <= 5)


def find_existing(items, ch):
    for v in items:
        if v.get('title') == title(ch):
            return v
    return None


def download(ch):
    item = VIDEOS[ch]
    local = ROOT / ('ch%02d.mp4' % ch)
    if local.exists() and local.stat().st_size == item['bytes']:
        return local
    local.unlink(missing_ok=True)
    src = 'disk:/Juno/clockwork rocket V2EL/' + item['file']
    subprocess.run(['/home/deepseek/deepseek/bin/yadisk', 'get', src, str(local)],
                   check=True, stdout=subprocess.DEVNULL)
    if local.stat().st_size != item['bytes']:
        raise RuntimeError('size mismatch ch%d' % ch)
    return local


def upload(ch):
    items = album_items()
    existing = find_existing(items, ch)
    if existing and ready(existing, ch):
        print('ch%02d already uploaded %s' % (ch, existing['id']), flush=True)
        STATE['chapters'][str(ch)] = {'video_id': existing['id'], 'done': True}
        save_state()
        return
    if existing:
        raise RuntimeError('ch%d exists but not ready: %s' % (ch, existing.get('id')))
    local = download(ch)
    print('ch%02d downloaded %d' % (ch, local.stat().st_size), flush=True)
    res = api('video.save', group_id=G, album_id=ALBUM, name=title(ch),
              description=description(ch), wallpost=0, repeat=0, no_comments=0)
    vid = res['video_id']
    STATE['chapters'][str(ch)] = {'video_id': vid, 'save': True, 'started': time.time()}
    save_state()
    print('ch%02d saved video_id %s' % (ch, vid), flush=True)
    cfg = 'url = ' + json.dumps(res['upload_url']) + '\n'
    proc = subprocess.run(['curl', '--silent', '--show-error', '--fail', '--connect-timeout', '30',
                           '--max-time', '1800', '--config', '-', '--form',
                           'video_file=@' + str(local)], input=cfg, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError('curl upload failed ch%d rc=%d %s' % (ch, proc.returncode, proc.stderr[:300]))
    try:
        ack = json.loads(proc.stdout)
    except ValueError:
        raise RuntimeError('upload ack not json ch%d' % ch)
    if 'video_id' in ack and int(ack['video_id']) != int(vid):
        raise RuntimeError('upload id mismatch ch%d' % ch)
    print('ch%02d uploaded, waiting processing' % ch, flush=True)
    for _ in range(60):
        time.sleep(10)
        q = api('video.get', videos='-%d_%d' % (G, vid))
        vs = q.get('items', [])
        if vs and ready(vs[0], ch):
            STATE['chapters'][str(ch)] = {'video_id': vid, 'done': True, 'duration': vs[0].get('duration')}
            save_state()
            local.unlink(missing_ok=True)
            print('ch%02d READY duration=%s' % (ch, vs[0].get('duration')), flush=True)
            return
    raise RuntimeError('processing timeout ch%d' % ch)


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for ch in range(1, 25):
        print('=== chapter %02d ===' % ch, flush=True)
        upload(ch)
    items = album_items()
    print('album count', len(items), flush=True)
    print('ALBUM DONE', flush=True)


if __name__ == '__main__':
    main()
