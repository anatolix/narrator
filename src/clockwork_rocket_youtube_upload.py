#!/usr/bin/env python3
import json, pathlib, subprocess, time, os, sys
import requests

ROOT = pathlib.Path('/home/deepseek/deepseek/work/yt-upload')
TOKEN_FILE = pathlib.Path('/tmp/google_token')
TOKEN = TOKEN_FILE.read_text().strip()
PLAYLIST = 'PLTsPp9Aofoyk'
PLAYLIST_URL = 'https://www.youtube.com/playlist?list=' + PLAYLIST
API = 'https://www.googleapis.com/youtube/v3/'
UP = 'https://www.googleapis.com/upload/youtube/v3/videos'
PROD = json.loads(pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v2EL/video-production.json').read_text())
VIDEOS = {v['chapter']: v for v in PROD['videos']}
AUDIO = json.loads(pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v2EL/production.json').read_text())
DUR = {ch: AUDIO['chapter_%02d' % ch]['duration_seconds'] for ch in range(1, 25)}
STATE_PATH = ROOT / 'state.json'
STATE = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {'chapters': {}}
LIMITS = {'quotaExceeded', 'uploadLimitExceeded', 'dailyLimitExceeded'}


def save():
    tmp = STATE_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(STATE, ensure_ascii=False, indent=2))
    os.replace(tmp, STATE_PATH)


def title(ch):
    return 'Заводная ракета — глава %02d/24 | Грег Иган (Clockwork Rocket, Greg Egan)' % ch


def desc(ch):
    return '''«Заводная ракета» (The Clockwork Rocket) Грега Игана. Глава %d из 24.

Любительская некоммерческая AI-адаптация: 24 главы, 16 ч 47 мин, 183 иллюстрации, встроенные русские субтитры.
Озвучка: ElevenLabs eleven_v4 по ролям; иллюстрации и монтаж — ИИ-пайплайн.
Плейлист: %s
Исходники: https://github.com/anatolix/narrator
Оригинал: Greg Egan, The Clockwork Rocket (2011). Права на текст принадлежат автору и переводчику.''' % (ch, PLAYLIST_URL)


def err(resp):
    try:
        e = resp.json().get('error', {})
        reasons = [x.get('reason') for x in e.get('errors', [])]
        msg = e.get('message', '')
    except ValueError:
        reasons, msg = [], resp.text[:300]
    return reasons, msg


def get(path, params):
    r = requests.get(API + path, params=params, headers={'Authorization': 'Bearer ' + TOKEN}, timeout=60)
    if r.status_code != 200:
        reasons, msg = err(r)
        if LIMITS.intersection(reasons):
            raise Limit('quota')
        raise RuntimeError('GET %s %s %s' % (path, r.status_code, reasons or msg))
    return r.json()


class Limit(Exception):
    pass


def download(ch):
    item = VIDEOS[ch]
    local = ROOT / ('ch%02d.mp4' % ch)
    if local.exists() and local.stat().st_size == item['bytes']:
        return local
    local.unlink(missing_ok=True)
    src = 'disk:/Juno/clockwork rocket V2EL/' + item['file']
    subprocess.run(['/home/deepseek/deepseek/bin/yadisk', 'get', src, str(local)], check=True,
                   stdout=subprocess.DEVNULL)
    if local.stat().st_size != item['bytes']:
        raise RuntimeError('size mismatch ch%d' % ch)
    return local


def upload(ch, local):
    size = local.stat().st_size
    body = {
        'snippet': {
            'title': title(ch), 'description': desc(ch),
            'tags': ['Грег Иган', 'Заводная ракета', 'аудиокнига', 'фантастика',
                     'AI озвучка', 'The Clockwork Rocket'],
            'categoryId': '22', 'defaultLanguage': 'ru', 'defaultAudioLanguage': 'ru',
        },
        'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False,
                   'embeddable': True, 'license': 'youtube', 'publicStatsViewable': True},
    }
    r = requests.post(UP, params={'uploadType': 'resumable', 'part': 'snippet,status',
                                 'notifySubscribers': 'false'},
                      json=body, headers={'Authorization': 'Bearer ' + TOKEN,
                                          'X-Upload-Content-Type': 'video/mp4',
                                          'X-Upload-Content-Length': str(size)}, timeout=60)
    if r.status_code not in (200, 201):
        reasons, msg = err(r)
        if LIMITS.intersection(reasons):
            raise Limit(str(reasons))
        raise RuntimeError('init %s %s %s' % (r.status_code, reasons, msg))
    loc = r.headers['Location']
    offset = 0
    with local.open('rb') as f:
        while offset < size:
            f.seek(offset)
            data = f.read(8 * 1024 * 1024)
            end = offset + len(data) - 1
            q = requests.put(loc, data=data, timeout=600, headers={
                'Content-Type': 'video/mp4',
                'Content-Range': 'bytes %d-%d/%d' % (offset, end, size),
            })
            if q.status_code in (200, 201):
                return q.json()['id']
            if q.status_code == 308:
                rng = q.headers.get('Range')
                offset = int(rng.split('-')[-1]) + 1 if rng else 0
                continue
            reasons, msg = err(q)
            if LIMITS.intersection(reasons):
                raise Limit(str(reasons))
            raise RuntimeError('upload %s %s %s' % (q.status_code, reasons, msg))
    raise RuntimeError('upload ended without final response ch%d' % ch)


def wait_processed(vid):
    for _ in range(120):
        time.sleep(10)
        d = get('videos', {'part': 'status,processingDetails,snippet', 'id': vid})
        v = d['items'][0]
        st = v['status']['uploadStatus']
        if st == 'processed':
            return v
        if st in ('failed', 'rejected', 'deleted'):
            raise RuntimeError('processing %s' % st)
    raise RuntimeError('processing timeout %s' % vid)


def add_playlist(vid):
    body = {'snippet': {'playlistId': PLAYLIST,
                        'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}
    r = requests.post(API + 'playlistItems', params={'part': 'snippet'}, json=body,
                      headers={'Authorization': 'Bearer ' + TOKEN}, timeout=60)
    if r.status_code not in (200, 201):
        reasons, msg = err(r)
        if LIMITS.intersection(reasons):
            raise Limit(str(reasons))
        raise RuntimeError('playlist insert %s %s %s' % (r.status_code, reasons, msg))
    return r.json()['id']


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for ch in range(1, 25):
        if STATE['chapters'].get(str(ch), {}).get('done'):
            print('ch%02d already done' % ch, flush=True)
            continue
        print('=== chapter %02d ===' % ch, flush=True)
        local = download(ch)
        print('downloaded %d' % local.stat().st_size, flush=True)
        try:
            vid = upload(ch, local)
            STATE['chapters'][str(ch)] = {'video_id': vid, 'uploaded': time.time()}
            save()
            print('uploaded', vid, flush=True)
            v = wait_processed(vid)
            print('processed duration', v.get('contentDetails', {}).get('duration'), flush=True)
            item = add_playlist(vid)
            STATE['chapters'][str(ch)] = {'video_id': vid, 'playlist_item': item, 'done': True,
                                          'duration': DUR[ch]}
            save()
            local.unlink(missing_ok=True)
            print('chapter %02d DONE' % ch, flush=True)
        except Limit as exc:
            print('LIMIT REACHED at chapter %02d: %s' % (ch, exc), flush=True)
            return 2
    print('ALL DONE', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
