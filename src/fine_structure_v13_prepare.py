#!/usr/bin/env python3
import json, hashlib, shutil, subprocess, re
from pathlib import Path

REPO = Path('/home/deepseek/deepseek/work/narrator')
PROJECT = REPO / 'books/fine-structure-elevenlabs-v13EL'
V12 = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v12EL')
V13 = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v13EL')
RUNNER = REPO / 'src/fine_structure_audio_v13.py'
PROD = json.loads((REPO / 'books/fine-structure-elevenlabs-v12EL/production.json').read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def title_for(ch):
    x = PROD[f'chapter_{ch:02}']
    path = x.get('delivery', {}).get('path') or x.get('disk_path')
    name = Path(path).name
    return re.sub(r'^\d+\s*-\s*', '', name).removesuffix('.mp3')


def main():
    summary = []
    for ch in range(1, 43):
        job = V13 / f'ch{ch:02}'
        job.mkdir(parents=True, exist_ok=True)
        cache = job / 'cache'
        if not cache.exists():
            subprocess.run(['cp', '-al', str(V12 / f'ch{ch:02}' / 'cache'), str(cache)], check=True)
        script = json.loads((PROJECT / f'chapters/ch{ch:02}/script.json').read_text())
        human = PROJECT / f'chapters/ch{ch:02}/human.md'
        cast = PROJECT / 'cast.json'
        shutil.copy2(PROJECT / f'chapters/ch{ch:02}/script.json', job / 'source-script.json')
        shutil.copy2(human, job / 'human.md')
        shutil.copy2(cast, job / 'cast.json')
        shutil.copy2(RUNNER, job / 'run_audio.py')
        old = json.loads((V12 / f'ch{ch:02}' / 'plan.json').read_text())
        by = {s['id']: s for s in script['segments']}
        chunks = []
        changed = 0
        for c in old['chunks']:
            rows = [by[i] for i in c['segment_ids']]
            assert all(r['role'] == c['role'] and r['source_block'] == c['source_block'] for r in rows)
            text = ' '.join(r['text'] for r in rows)
            spoken = ' '.join(r['spoken_text'] for r in rows)
            if text != c['text']:
                changed += 1
            chunks.append({**c, 'text': text, 'spoken_text': spoken,
                           'gap_after': rows[-1]['gap_after']})
        title = title_for(ch)
        plan = {
            'version': 'v13EL', 'chapter': ch, 'authorized_chapters': [ch],
            'explicit_user_authorization': 'Пересобери fine structure, сделай v13',
            'source_script_sha256': sha(job / 'source-script.json'),
            'human_sha256': sha(job / 'human.md'),
            'cast_sha256': sha(job / 'cast.json'),
            'model_id': old['model_id'], 'language_code': old['language_code'],
            'voice_settings': old['voice_settings'], 'output_format': old['output_format'],
            'chunks': chunks,
            'estimated_text_characters': sum(len(c['text']) for c in chunks),
            'source_stress_count': sum(c['spoken_text'].count('\u0301') for c in chunks),
            'title': f'{ch:02} — {title}',
            'output_name': f'{ch:02} - {title}.mp3',
        }
        (job / 'plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        missing = sum(1 for c in chunks if c['spoken_text'].strip() != '[]' and changed and True)
        # per-chunk cache validity is checked after seeding
        miss_chunks = []
        for c in chunks:
            if c['spoken_text'].strip() == '[]':
                continue
            p = {'text': c['text'], 'voice_id': c['voice_id'], 'model_id': plan['model_id'],
                 'language_code': plan['language_code'], 'voice_settings': plan['voice_settings'],
                 'output_format': plan['output_format']}
            key = hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if not (cache / f'{key}.mp3').exists() or not (cache / f'{key}.json').exists():
                miss_chunks.append(c['id'])
        # unchanged chapter: reuse the v12 master, no assembly needed
        if changed == 0:
            rec = json.loads((V12 / f'ch{ch:02}' / 'audio-receipt.json').read_text())
            master = V12 / f'ch{ch:02}' / rec['file']
            assert master.is_file(), (ch, master)
            shutil.copy2(master, job / plan['output_name'])
        summary.append({'chapter': ch, 'changed_chunks': changed, 'missing_chunks': len(miss_chunks),
                        'title': title, 'reused_master': changed == 0})
        print(ch, 'changed', changed, 'missing', len(miss_chunks), 'reused', changed == 0, flush=True)
    (V13 / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('TOTAL changed chunks', sum(x['changed_chunks'] for x in summary),
          'missing', sum(x['missing_chunks'] for x in summary),
          'changed chapters', sum(1 for x in summary if x['changed_chunks']))

if __name__ == '__main__':
    main()
