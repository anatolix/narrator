#!/usr/bin/env python3
"""Offline Fine Structure v12EL compiler. No networking, TTS, credentials or ffmpeg.

prepare: snapshot role scripts, convert existing stress, create phrase manifests.
build: join manually authored chapters/chNN/intonation.json into JSON and readable Markdown.
validate: check source hashes, exact spoken content/stress, roles and annotations.
"""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO / 'books/fine-structure-roles_full'
DEFAULT_OUTPUT = REPO / 'books/fine-structure-elevenlabs-v12EL'
ACUTE = '\u0301'
VOWELS = 'аеёиоуыэюяАЕЁИОУЫЭЮЯ'

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def convert_stress(text):
    """Only move EXISTING +vowel markers to vowel+U0301; never infer stresses."""
    return re.sub(r'\+([' + VOWELS + '])', lambda m: m[1] + ACUTE, text)

def sentence_spans(text):
    """Conservative cuts; retain exact spans including separator whitespace.

    Decimal dots, lowercase ellipsis continuations and single-letter initials
    stay intact. A source block may be several sentences but never changes role.
    """
    cuts = [0]
    for match in re.finditer(r'[.!?…]+[»”"\)\]]*\s+(?=[А-ЯЁA-Z0-9«“])', text):
        if re.search(r'(?:^|\s)[А-ЯЁA-Z]\.$', text[:match.start() + 1]):
            continue
        cuts.append(match.end())
    cuts.append(len(text))
    return [(a, b, text[a:b]) for a, b in zip(cuts, cuts[1:]) if b > a]

def prepare(source=DEFAULT_SOURCE, output=DEFAULT_OUTPUT):
    source, output = Path(source), Path(output)
    paths = sorted(source.glob('roles_full-ch*.md'))
    if len(paths) != 42:
        raise ValueError(f'Expected 42 chapters, found {len(paths)}')
    issues, chapters, all_roles = [], [], {}
    for src in paths:
        ch = int(re.search(r'ch(\d+)', src.name)[1])
        raw = src.read_bytes()
        dest = output / 'source' / src.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        cast, gap, segments, blocks = {}, .5, [], []
        for ln, line in enumerate(raw.decode('utf-8').splitlines(), 1):
            if not line.strip():
                continue
            if line.startswith('@gap:'):
                gap = float(line.split(':', 1)[1])
                continue
            if line.startswith('@'):
                role, settings = line[1:].split(':', 1)
                cast[role] = settings.strip()
                all_roles.setdefault(role, {'voice_id': None, 'status': 'UNASSIGNED', 'legacy_settings': {}})['legacy_settings'][f'{ch:02}'] = settings.strip()
                continue
            match = re.match(r'^([^:]+):\s*(.+)$', line)
            if match:
                role, original = match.groups()
            elif ch == 20 and ln == 305 and line == 'отвеч+ает Му+ока.':
                role, original = 'ДИКТОР', line
                issues.append({'chapter': ch, 'line': ln, 'type': 'untagged_narrator_attribution', 'action': 'Explicitly assign ДИКТОР in new project only', 'original': line})
            else:
                raise ValueError(f'Unparsed source line: {src.name}:{ln}: {line}')
            if role not in cast:
                issues.append({'chapter': ch, 'line': ln, 'type': 'legacy_voice_unassigned', 'role': role, 'action': 'Preserve utterance; require ElevenLabs cast assignment'})
                cast[role] = None
                all_roles.setdefault(role, {'voice_id': None, 'status': 'UNASSIGNED', 'legacy_settings': {}})['legacy_settings'][f'{ch:02}'] = None
            spoken = convert_stress(original)
            for bad in re.finditer(r'\+', spoken):
                issues.append({'chapter': ch, 'line': ln, 'type': 'malformed_stress', 'original': original, 'context': spoken[max(0, bad.start()-20):bad.start()+25]})
            block_id = len(blocks) + 1
            blocks.append({'id': block_id, 'source_line': ln, 'role': role, 'source_text': original, 'converted_text': spoken})
            spans = sentence_spans(spoken)
            for n, (a, b, fragment) in enumerate(spans, 1):
                segments.append({'id': len(segments)+1, 'role': role, 'spoken_text': fragment.strip(), 'source_block': block_id, 'source_line': ln, 'source_span': [a,b], 'source_fragment': fragment, 'gap_after': gap if n == len(spans) else 0.0})
        doc = {'format': 'Fine Structure v12EL working source; NOT FOR SYNTHESIS', 'version': 'v12EL', 'chapter': ch, 'model_id': 'eleven_v4', 'language_code': 'ru', 'synthesis_status': 'NOT_RUN', 'synthesis_allowed': False, 'voice_assignment': 'REQUIRED: approve ElevenLabs cast before synthesis', 'source': {'path': f'../fine-structure-roles_full/{src.name}', 'sha256': sha(raw)}, 'roles': {r:r for r in cast}, 'legacy_cast': cast, 'default_gap': gap, 'source_blocks': blocks, 'segments': segments}
        write_json(output/'chapters'/f'ch{ch:02}'/'source.json', doc)
        chapters.append({'chapter': ch, 'source_sha256': sha(raw), 'blocks': len(blocks), 'phrases': len(segments)})
    write_json(output/'cast.json', {'status':'UNASSIGNED_NO_SYNTHESIS', 'roles':all_roles})
    write_json(output/'source-issues.json', issues)
    write_json(output/'manifest.json', {'version':'v12EL', 'status':'INTONATION_IN_PROGRESS_NO_SYNTHESIS', 'chapters':chapters})
    return chapters

def approved_repairs(output):
    """Explicit text-safe structural normalizations, never silently applied."""
    p = Path(output)/'normalizations.json'
    repairs = read_json(p) if p.exists() else []
    return {(r['chapter'], r['source_line']): r for r in repairs}

def normalized(text, repair):
    if repair is None:
        return text
    old, new = repair['before'], repair['after']
    if text.count(old) != 1:
        raise ValueError('Normalization must match exactly once')
    if old.replace('+','').replace(ACUTE,'') != new.replace(ACUTE,''):
        raise ValueError('Normalization would change spoken letters or punctuation')
    return text.replace(old, new)

def check_annotations(doc, annotation):
    rows = annotation['segments']
    expected = [s['id'] for s in doc['segments']]
    if [r['id'] for r in rows] != expected:
        raise ValueError(f"Chapter {doc['chapter']}: annotation coverage/order differs")
    if annotation.get('source_sha256') != doc['source']['sha256']:
        raise ValueError('Annotation source hash differs')
    if annotation.get('review_method') != 'contextual_manual_read':
        raise ValueError('Contextual reading required')
    for row in rows:
        tags = row['tags']
        if not (1 <= len(tags) <= 2 and all(re.fullmatch(r'[a-z][a-z -]*', t) for t in tags)):
            raise ValueError(f'Invalid delivery tags: {tags}')
        if not row.get('direction', '').strip():
            raise ValueError('Empty performance direction')
    return rows

def build(output=DEFAULT_OUTPUT):
    output = Path(output)
    repairs = approved_repairs(output)
    docs = sorted((output/'chapters').glob('ch*/source.json'))
    if len(docs) != 42:
        raise ValueError('Expected 42 source manifests')
    prepared = []
    # Fail before touching final artifacts if a chapter lacks annotations.
    for path in docs:
        doc = read_json(path)
        ann = read_json(output/'chapters'/f"ch{doc['chapter']:02}"/'intonation.json')
        prepared.append((doc, check_annotations(doc,ann)))
    totals = collections.Counter()
    for doc, ann in prepared:
        ch = doc['chapter']
        segments = []
        md = [f'# Тонкая структура / Fine Structure — v12EL — глава {ch:02}', '', '**Снимок сценария ElevenLabs. Текущие голоса — в cast.json; состояние озвучки и разрешённые главы — в production.json (если создан).**', '', 'Ударения перенесены из зафиксированного исходника. Ремарки в цитатах не озвучивать. В движок отправляется только `text` из JSON, а не весь документ.', '', f"Исходник: `roles_full-ch{ch:02}.md`, SHA-256 `{doc['source']['sha256']}`.", '', '---', '']
        for src, direction in zip(doc['segments'], ann):
            repair = repairs.get((ch, src['source_line']))
            spoken = src['spoken_text']
            if repair and repair['before'] in spoken:
                spoken = normalized(spoken, repair)
            tags = direction['tags']
            prefix = ' '.join(f'[{t}]' for t in tags)
            row = {**src, 'spoken_text': spoken, 'text': f'{prefix} {spoken}', 'tags': tags, 'direction': direction['direction']}
            if '+' in spoken:
                raise ValueError(f'Unresolved malformed stress in chapter {ch}, phrase {src["id"]}')
            segments.append(row)
            md += [f"> {src['id']:04} **{src['role']}** · {prefix} /{direction['direction']}/", '', spoken, '']
            totals.update(tags)
        final = {k:v for k,v in doc.items() if k not in ('source_blocks','segments','format')}
        final.update({'format':'Per-role TTS segments; send only each text value to the engine, not the entire JSON file', 'synthesis_status':'NOT_RUN_V12EL_SCRIPT_ONLY', 'synthesis_allowed':False, 'audio_verified':False, 'intonation_review':'CONTEXTUAL_TEXT_REVIEW_AUDIO_NOT_TESTED', 'segments':segments})
        write_json(output/'chapters'/f'ch{ch:02}'/'script.json',final)
        human = output/'chapters'/f'ch{ch:02}'/'human.md'
        human.parent.mkdir(parents=True, exist_ok=True)
        human.write_text('\n'.join(md),encoding='utf-8')
    manifest=read_json(output/'manifest.json')
    manifest.update({'status':'SCRIPT_READY_NO_SYNTHESIS','synthesis_allowed':False,'voice_assignment':'UNASSIGNED','tag_counts':dict(totals),'phrase_count':sum(len(d['segments']) for d,_ in prepared)})
    write_json(output/'manifest.json',manifest)
    return validate(output)

def validate(output=DEFAULT_OUTPUT):
    output=Path(output)
    repairs=approved_repairs(output)
    vocabulary=read_json(output/'tag-vocabulary.json')
    report={'version':'v12EL','chapters':0,'phrases':0,'source_blocks':0,'stress_marks':0,'normalizations':len(repairs),'synthesis_calls':0,'checks':[]}
    for path in sorted((output/'chapters').glob('ch*/source.json')):
        doc=read_json(path);ch=doc['chapter'];final=read_json(output/'chapters'/f'ch{ch:02}'/'script.json')
        snapshot=output/'source'/f'roles_full-ch{ch:02}.md'
        if sha(snapshot.read_bytes())!=doc['source']['sha256']:
            raise ValueError('Snapshot hash mismatch')
        lines=snapshot.read_text(encoding='utf-8').splitlines()
        expected_lines=[i for i,line in enumerate(lines,1) if line.strip() and not line.startswith('@')]
        if [b['source_line'] for b in doc['source_blocks']] != expected_lines:
            raise ValueError('Source line omitted or duplicated')
        for block in doc['source_blocks']:
            line=lines[block['source_line']-1]
            match=re.match(r'^([^:]+):\s*(.+)$',line)
            if match:
                if (block['role'],block['source_text']) != match.groups():
                    raise ValueError('Source block no longer matches original line')
            elif not (ch==20 and block['source_line']==305 and block['role']=='ДИКТОР' and block['source_text']==line=='отвеч+ает Му+ока.'):
                raise ValueError('Unknown source-role recovery')
        if final['synthesis_status']!='NOT_RUN_V12EL_SCRIPT_ONLY' or final['audio_verified'] is not False:
            raise ValueError('Incorrect synthesis/review metadata')
        rows=check_annotations(doc,read_json(output/'chapters'/f'ch{ch:02}'/'intonation.json'))
        for row in rows:
            mapped=[]
            for tag in row['authored_tags']:
                value=vocabulary['aliases'][tag]
                if value and value not in mapped:mapped.append(value)
            if row['tags']!=(mapped or [vocabulary['fallback']]):
                raise ValueError('Delivery vocabulary normalization mismatch')
        if len(final['segments'])!=len(doc['segments']) or final['synthesis_allowed'] is not False:
            raise ValueError('Final segment coverage or synthesis guard mismatch')
        for block in doc['source_blocks']:
            fragments=[s for s in doc['segments'] if s['source_block']==block['id']]
            rebuilt=''.join(s['source_fragment'] for s in fragments)
            if rebuilt!=convert_stress(block['source_text']):
                raise ValueError(f'Source reconstruction mismatch ch{ch} block{block["id"]}')
            if any(s['role']!=block['role'] for s in fragments):
                raise ValueError('Role changed')
            for s in fragments:
                a,b=s['source_span']
                if rebuilt[a:b]!=s['source_fragment']:
                    raise ValueError('Span mismatch')
        md=(output/'chapters'/f'ch{ch:02}'/'human.md').read_text(encoding='utf-8')
        # Every body paragraph is generated directly from the same JSON text.
        bodies=[line for line in md.split('\n---\n',1)[1].splitlines() if line and not line.startswith('> ')]
        if bodies!=[s['spoken_text'] for s in final['segments']]:
            raise ValueError('Markdown and JSON differ')
        for base,s,ann in zip(doc['segments'],final['segments'],rows):
            expected=base['spoken_text']; repair=repairs.get((ch,base['source_line']))
            if repair and repair['before'] in expected:expected=normalized(expected,repair)
            if s['id']!=base['id'] or s['role']!=base['role'] or s['spoken_text']!=expected:
                raise ValueError('Text, stress or role changed')
            if s['tags']!=ann['tags'] or s['direction']!=ann['direction']:
                raise ValueError('Annotation differs')
            if s['text']!=' '.join(f'[{t}]' for t in s['tags'])+' '+expected:
                raise ValueError('Engine text differs')
            if s['gap_after']!=base['gap_after']:
                raise ValueError('Pause changed')
            report['stress_marks']+=expected.count(ACUTE)
        report['chapters']+=1;report['phrases']+=len(final['segments']);report['source_blocks']+=len(doc['source_blocks'])
    if report['chapters']!=42:raise ValueError('Missing chapters')
    report['checks']=['42 source snapshots SHA-256','complete phrase and role coverage','lossless source-block reconstruction','existing stress preservation with explicit normalization list','contextual annotation coverage','JSON/Markdown equality','source paragraph gaps preserved; no added inter-sentence gap','synthesis disabled']
    report['result']='PASS'
    write_json(output/'validation.json',report)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['prepare','build','validate'])
    p.add_argument('--source',type=Path,default=DEFAULT_SOURCE)
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    a=p.parse_args()
    result=prepare(a.source,a.output) if a.stage=='prepare' else globals()[a.stage](a.output)
    print(json.dumps(result,ensure_ascii=False,indent=2))
