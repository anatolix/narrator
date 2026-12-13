#!/usr/bin/env python3
"""Move strong emotion from narrator attributions after a dialogue line onto that dialogue,
then neutralize the narrator attribution. Fine Structure v12EL only."""
import json, re, collections
from pathlib import Path

BASE = Path('/home/deepseek/deepseek/work/narrator/books/fine-structure-elevenlabs-v12EL')
STRONG = set('accusing alarmed amused angry anticipatory anxious apologetic awed bitter breathless commanding concerned defensive desperate dismissive emphatic excited frustrated hopeful horrified hushed impatient incredulous insisting ironic menacing ominous panicked persuasive playful pleading proud questioning reassuring regretful relieved resigned resolute sarcastic shocked skeptical sorrowful tense uncertain urgent weary'.split())
VERBS = r'(сказал|сказала|сказали|ответил|ответила|спросил|спросила|проговорил|проговорила|произнес|произнесла|добавил|добавила|продолжил|продолжила|заметил|заметила|повторил|повторила|крикнул|крикнула|прошептал|прошептала|пробормотал|пробормотала|возразил|возразила|согласился|согласилась|сообщил|сообщила|объявил|объявила|пояснил|пояснила|признался|призналась|прибавил|прибавила|перебил|перебила|подтвердил|подтвердила|проворчал|проворчала|говорит|спрашивает|отвечает|добавляет|продолжает|замечает|повторяет|кричит|шепчет|бормочет|возражает|соглашается|сообщает|объявляет|поясняет|признается|перебивает|подтверждает|спрашивают|отвечают|говорят|произносит)'


def re_prefix(tags):
    return ' '.join(f'[{t}]' for t in tags) + ' '


def set_human(human, sid, role, tags, direction):
    pat = re.compile(r'^> %04d \*\*[^*]+\*\* · .*$' % sid, re.M)
    new = f'> {sid:04d} **{role}** · {" ".join(f"[{t}]" for t in tags)} /{direction}/'
    human, n = pat.subn(new, human)
    if n != 1:
        raise RuntimeError(f'human line not unique for id {sid}: {n}')
    return human


def main():
    changes = []
    per = collections.Counter()
    for ch in range(1, 43):
        folder = BASE / f'chapters/ch{ch:02}'
        sp, hp, ip = folder/'script.json', folder/'human.md', folder/'intonation.json'
        script = json.loads(sp.read_text(encoding='utf-8'))
        human = hp.read_text(encoding='utf-8')
        inton = json.loads(ip.read_text(encoding='utf-8'))
        ib = {x['id']: x for x in inton['segments']}
        segs = script['segments']
        for i, s in enumerate(segs):
            if s['role'] != 'ДИКТОР' or not (set(s.get('tags', [])) & STRONG):
                continue
            t = s['spoken_text'].lower().replace('\u0301', '')
            if not re.search(r'\b' + VERBS + r'\b', t):
                continue
            if i == 0:
                continue
            prev = segs[i-1]
            if prev['role'] == 'ДИКТОР':
                continue
            strong_now = [x for x in s['tags'] if x in STRONG]
            moved = None
            if not (set(prev.get('tags', [])) & STRONG):
                moved = strong_now[0]
                pt = list(prev.get('tags', []))
                if moved not in pt:
                    if len(pt) >= 2:
                        pt[-1] = moved
                    else:
                        pt.append(moved)
                prev['tags'] = pt
                prev['text'] = re_prefix(pt) + prev['spoken_text']
                if prev['id'] in ib:
                    ib[prev['id']]['tags'] = pt
                human = set_human(human, prev['id'], prev['role'], pt, prev['direction'])
            s['tags'] = ['measured']
            s['direction'] = 'Коротко, нейтрально; не изображать.'
            s['text'] = re_prefix(s['tags']) + s['spoken_text']
            if s['id'] in ib:
                ib[s['id']]['tags'] = ['measured']
                ib[s['id']]['direction'] = s['direction']
            human = set_human(human, s['id'], s['role'], s['tags'], s['direction'])
            changes.append({'chapter': ch, 'dialogue_id': prev['id'], 'dialogue_role': prev['role'],
                            'moved_tag': moved, 'narrator_id': s['id'], 'narrator_text': s['spoken_text']})
            per[ch] += 1
        sp.write_text(json.dumps(script, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        hp.write_text(human, encoding='utf-8')
        ip.write_text(json.dumps(inton, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    out = {'version': 'v12EL', 'rule': 'narrator speech attribution after dialogue: strong tags moved to dialogue when missing; narrator -> measured',
           'count': len(changes), 'per_chapter': dict(sorted(per.items())), 'changes': changes}
    (BASE/'narrator-emotion-fixes.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'count': len(changes), 'per_chapter': dict(sorted(per.items()))}, ensure_ascii=False))

if __name__ == '__main__':
    main()
