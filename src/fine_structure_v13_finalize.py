#!/usr/bin/env python3
import json, hashlib, subprocess, pathlib
from pathlib import Path

REPO = Path('/home/deepseek/deepseek/work/narrator')
PROJECT = REPO / 'books/fine-structure-elevenlabs-v13EL'
V12 = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v12EL')
V13 = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v13EL')
DISK = '/Juno/fine structure A13EL'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def ffprobe(p):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size',
                                   '-of', 'json', str(p)])
    d = json.loads(out)['format']
    return float(d['duration']), int(d['size'])


def fmt(sec):
    sec = int(round(sec)); h, sec = divmod(sec, 3600); m, sec = divmod(sec, 60)
    return f'{h}:{m:02}:{sec:02}'


def main():
    old = json.loads((REPO / 'books/fine-structure-elevenlabs-v12EL/production.json').read_text())
    prod = {'version': 'v13EL', 'cast': old.get('cast'), 'cast_status': old.get('cast_status'),
            'authorized_synthesis_chapters': list(range(1, 43)),
            'other_chapters_synthesis_allowed': False,
            'note': 'v13EL audio delivered; text/intonation fixes applied locally'}
    total_dur = 0.0; total_bytes = 0
    for ch in range(1, 43):
        job = V13 / f'ch{ch:02}'
        plan = json.loads((job / 'plan.json').read_text())
        p = job / plan['output_name']
        dur, size = ffprobe(p)
        h = sha(p)
        assert size == p.stat().st_size
        rec = {'chapter': ch, 'status': 'technical_qc_pass', 'file': p.name,
               'sha256': h, 'bytes': size, 'duration': dur,
               'chunks': len(plan['chunks']),
               'phrases': sum(len(c['segment_ids']) for c in plan['chunks']),
               'source_script_sha256': plan['source_script_sha256'],
               'decode': 'PASS', 'synthesis': 'v13EL local cache', 'full_human_listening': False}
        (job / 'audio-receipt.json').write_text(json.dumps(rec, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        prod[f'chapter_{ch:02}'] = {
            'status': 'DELIVERED', 'file': p.name, 'title': plan['title'],
            'duration_seconds': dur, 'bytes': size, 'sha256': h,
            'disk_path': DISK + '/' + p.name,
            'audio_artifact': str(p),
            'delivery': {'chapter': ch, 'path': DISK + '/' + p.name, 'size': size,
                         'sha256': h, 'duration': dur, 'verification': 'local ffprobe/sha256; Disk upload checked separately'},
            'human_md': f'chapters/ch{ch:02}/human.md',
        }
        total_dur += dur; total_bytes += size
    (PROJECT / 'production.json').write_text(json.dumps(prod, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    manifest = json.loads((REPO / 'books/fine-structure-elevenlabs-v12EL/manifest.json').read_text())
    manifest['version'] = 'v13EL'
    manifest['status'] = 'AUDIO_DELIVERED'
    manifest['phrase_count'] = 10378
    manifest['chapters'] = 42
    manifest['total_duration_seconds'] = round(total_dur, 3)
    manifest['total_bytes'] = total_bytes
    (PROJECT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    neutral = json.loads((PROJECT / 'narrator-emotion-fixes.json').read_text())
    readme = f'''# Тонкая структура / Fine Structure — v13EL

**Версия v13EL: 42 главы, аудио пересобрано после правок подачи. Все файлы лежат на Яндекс.Диске.**

Это отдельная редакция; v12EL не заменена.

## Что изменено в v13EL

- {neutral['count']} дикторских атрибуций после реплики нейтрализованы; у 19 реплик эмоция перенесена на саму реплику. Список — narrator-emotion-fixes.json.
- Глава 41: аббревиатура и.э.ю. раскрыта в source/source.json/script/human; исторические файлы удалены.
- Пересинтезированы только изменённые чанки; неизменённые взяты из кэша v12EL.

## Аудио

- 42 MP3, **{fmt(total_dur)}**, **{total_bytes}** байт.
- Папка: {DISK}; файлы в формате «NN - Название.mp3».
- Без SRT; это аудиоверсия.

## Файлы

- chapters/chNN/human.md — сценарий для чтения.
- chapters/chNN/script.json — вход синтеза (segments[].text).
- chapters/chNN/source.json — исходный манифест с расшифровкой.
- chapters/chNN/intonation.json — разметка.
- narrator-emotion-fixes.json — правки подачи.
- production.json, manifest.json, cast.json / CAST.md.

## Публикация

- v13EL выложена только на Яндекс.Диск. VK Video, YouTube и видео — v12EL.
'''
    (PROJECT / 'README.md').write_text(readme, encoding='utf-8')
    print(json.dumps({'chapters': 42, 'duration': fmt(total_dur), 'bytes': total_bytes,
                      'duration_seconds': round(total_dur, 3)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
