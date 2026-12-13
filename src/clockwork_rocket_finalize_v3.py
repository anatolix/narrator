#!/usr/bin/env python3
import json, pathlib, re
import requests

TOKEN = pathlib.Path('/home/deepseek/deepseek/.secrets/yandex-oauth-token').read_text().strip()
BASE = pathlib.Path('/home/deepseek/deepseek/work/narrator/books/clockwork-rocket-elevenlabs-v3EL')
AUDIO_DIR = 'disk:/Juno/clockwork rocket v3EL'
VIDEO_DIR = 'disk:/Juno/clockwork rocket V3EL'


def listing(path):
    out = []
    for off in range(0, 200, 100):
        r = requests.get('https://cloud-api.yandex.net/v1/disk/resources',
                         params={'path': path, 'limit': 100, 'offset': off,
                                 'fields': '_embedded.items.name,_embedded.items.size,_embedded.items.md5,_embedded.items.type'},
                         headers={'Authorization': 'OAuth ' + TOKEN}, timeout=60)
        r.raise_for_status()
        items = r.json()['_embedded']['items']
        out += [x for x in items if x.get('type') == 'file']
        if len(items) < 100:
            break
    return out


def fmt(sec):
    sec = int(round(sec)); h, sec = divmod(sec, 3600); m, sec = divmod(sec, 60)
    return f'{h}:{m:02}:{sec:02}'


def main():
    prod = json.loads((BASE / 'production.json').read_text(encoding='utf-8'))
    aud = listing(AUDIO_DIR); vid = listing(VIDEO_DIR)
    aud_names = {x['name'] for x in aud}; vid_names = {x['name'] for x in vid}
    assert len(aud) == 48 and len(aud_names) == 48, ('audio', len(aud), len(aud_names))
    assert len(vid) == 24 and len(vid_names) == 24, ('video', len(vid), len(vid_names))
    assert not [n for n in aud_names if re.search(r' \(\d+\)\.', n)]
    assert not [n for n in vid_names if re.search(r' \(\d+\)\.', n)]
    chapters = []
    total_duration = 0.0
    for ch in range(1, 25):
        rec = prod[f'chapter_{ch:02}']
        total_duration += float(rec['duration_seconds'])
        chapters.append({'chapter': ch, 'duration_seconds': rec['duration_seconds'],
                         'bytes': rec['bytes'], 'sha256': rec['sha256'],
                         'mp3': f'clockwork-rocket-v3EL-ch{ch:02}.mp3',
                         'srt': f'clockwork-rocket-v3EL-ch{ch:02}.srt'})
    audio_summary = {'version': 'v3EL', 'folder': AUDIO_DIR, 'files': 48,
                     'total_bytes': sum(int(x['size']) for x in aud),
                     'total_duration_seconds': round(total_duration, 3),
                     'total_duration': fmt(total_duration), 'chapters': chapters}
    (BASE / 'audio-production.json').write_text(json.dumps(audio_summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    videos = []
    total_video = 0
    for ch in range(1, 25):
        name = f'clockwork-rocket-v3EL-ch{ch:02}.mp4'
        item = next(x for x in vid if x['name'] == name)
        total_video += int(item['size'])
        videos.append({'chapter': ch, 'file': name, 'bytes': int(item['size']), 'md5': item.get('md5')})
    video_summary = {'version': 'v3EL', 'folder': VIDEO_DIR, 'count': 24, 'total_bytes': total_video,
                     'videos': videos}
    (BASE / 'video-production.json').write_text(json.dumps(video_summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    neutral = json.loads((BASE / 'narrator-neutralized.json').read_text(encoding='utf-8'))
    readme = f'''# Заводная ракета / Clockwork Rocket — ElevenLabs v3EL

**Версия v3EL: нейтрализованы дикторские атрибуции, аудио и видео пересобраны. Все 24 главы лежат на Яндекс.Диске.**

Это отдельная редакция на ElevenLabs; v2EL не заменена — обе версии существуют независимо.

## Что изменено в v3EL

- {neutral['count']} чистых атрибуций диктора (короткие «сказал», «прошептала», «заметила» и т. п.)
  переведены в [measured] с ремаркой без нажима. Полный список — narrator-neutralized.json.
- Перенесены правки ударений: крупнЕ́е, само́й потре́бности (гл. 10),
  в само́м университе́те (гл. 11), прочнЕ́е (гл. 12).
- Аудио и видео полностью пересобраны из кэша v2EL; неизменённые чанки не синтезировались заново.

## Аудио

- 24 MP3 + 24 SRT, **{audio_summary['total_duration']}**, {audio_summary['total_bytes']} байт.
- Папка: {AUDIO_DIR}; файлы clockwork-rocket-v3EL-chNN.mp3 и .srt.

## Видео

- 24 MP4, {total_video} байт; 1920x1080, H.264 3 fps, AAC 128k, встроенные русские субтитры mov_text.
- Папка: {VIDEO_DIR}; файлы clockwork-rocket-v3EL-chNN.mp4.

## Файлы

- chapters/chNN/human.md — сценарий для чтения.
- chapters/chNN/script.json — вход синтеза: в TTS передаётся segments[].text.
- chapters/chNN/intonation.json — разметка для повторной сборки.
- narrator-neutralized.json — список нейтрализованных атрибуций.
- audio-production.json, video-production.json — размеры, длительности, хеши.
- cast.json / CAST.md, manifest.json, tag-vocabulary.json.

## Публикация

- v3EL выложена только на Яндекс.Диск. VK Video и YouTube содержат v2EL.
'''
    (BASE / 'README.md').write_text(readme, encoding='utf-8')
    print(json.dumps({'audio_bytes': audio_summary['total_bytes'], 'audio_duration': audio_summary['total_duration'],
                      'video_bytes': total_video, 'neutralized': neutral['count']}, ensure_ascii=False))

if __name__ == '__main__':
    main()
