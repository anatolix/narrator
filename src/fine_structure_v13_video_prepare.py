#!/usr/bin/env python3
import json, hashlib, shutil, subprocess
from pathlib import Path

V12V = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/video-v12EL')
V13A = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v13EL')
OUT = Path('/home/deepseek/deepseek/work/fine-v13/videojobs')
PROD = json.loads(Path('/home/deepseek/deepseek/work/narrator/books/fine-structure-elevenlabs-v13EL/production.json').read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for ch in range(1, 43):
        src = V12V / f'ch{ch:02}'
        job = V13A / f'ch{ch:02}'
        plan = json.loads((job/'plan.json').read_text())
        audio = job / plan['output_name']
        prod = PROD[f'chapter_{ch:02}']
        dur = float(prod['duration_seconds'])
        m = json.loads((src/'manifest.json').read_text())
        m['audio_source'] = str(audio)
        m['audio_sha256'] = sha(audio)
        m['audio_bytes'] = audio.stat().st_size
        m['duration'] = dur
        m['approved_for_render'] = True
        m['subtitle_sha256'] = sha(src/'subtitles.srt')
        m['scenes'][-1]['end'] = dur
        m['scenes'][-1]['frame_end'] = round(dur * 2)
        assert m['scenes'][-1]['frame_end'] > m['scenes'][-1]['frame_start'], (ch, m['scenes'][-1])
        d = OUT / f'ch{ch:02}'; d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src/'subtitles.srt', d/'subtitles.srt')
        if (d/'audio.mp3').exists(): (d/'audio.mp3').unlink()
        try:
            (d/'audio.mp3').hardlink_to(audio)
        except OSError:
            shutil.copy2(audio, d/'audio.mp3')
        (d/'manifest.json').write_text(json.dumps(m, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(ch, len(m['scenes']), m['scenes'][-1]['frame_end'], m['file'], flush=True)


if __name__ == '__main__':
    main()
