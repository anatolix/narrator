#!/usr/bin/env python3
"""Offline Clockwork Rocket v2EL compiler. No networking, TTS, credentials or ffmpeg.

build: read 24 role scripts, convert existing +vowel stress to U+0301, split into
       sentence-level phrases, generate a first-pass ElevenLabs intonation, write
       human.md + script JSON per chapter, cast and manifest.
validate: re-parse sources and check hashes, letters, roles, phrase coverage,
          tags and Markdown/JSON equality.

The intonation here is a generated rule-based first pass, not hand-authored
acting direction. It is explicitly marked as needing human review.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / 'books/clockwork-rocket-roles_full'
OUTPUT = REPO / 'books/clockwork-rocket-elevenlabs-v2EL'
ACUTE = '\u0301'
VOWELS = 'аеёиоуыэюяАЕЁИОУЫЭЮЯ'
VERSION = 'v2EL'
CHAPTERS = 24
DEFAULT_GAP = 0.5

# Source role typos that would put male Dario's lines on the female Daria voice.
# Explicit, line-addressed corrections; the spoken text is untouched.
ROLE_FIXES = {
    ('roles_full-ch01.md', 433): 'ДАРИО',
    ('roles_full-ch01.md', 437): 'ДАРИО',
    ('roles_full-ch01.md', 655): 'ДАРИО',
    ('roles_full-ch01.md', 659): 'ДАРИО',
    ('roles_full-ch01.md', 671): 'ДАРИО',
}

# All-caps title words make ElevenLabs spell the name as letters ("И-Г-А-Н").
# Restore normal capitalisation; the letters and stress stay the same.
TEXT_FIXES = {
    ('roles_full-ch01.md', 35): [('ИГ+АН Заводн+ая', '+Иган — Заводн+ая'), ('РАК+ЕТА', 'Рак+ета'), ('Всел+енная-1', 'Всел+енная од+ин')],
    ('roles_full-ch01.md', 37): [('(The Orthogonal -1)', '(The Orthogonal one)')],
}

# Review-confirmed stress corrections. Applied to the source before +vowel -> acute
# conversion; the extra capital letter is what forces ElevenLabs to stress the
# right syllable in words where the model otherwise defaults incorrectly.
STRESS_FIXES = {
    ('roles_full-ch10.md', 191): [('крупн+ее', 'крупн+Ее')],
    ('roles_full-ch10.md', 627): [('с+амой', 'сам+ой')],
    ('roles_full-ch11.md', 635): [('с+амом', 'сам+ом')],
    ('roles_full-ch12.md', 1051): [('прочн+ее', 'прочн+Ее')],
}

CANONICAL_TAGS = [
    'accusing', 'alarmed', 'amused', 'angry', 'anticipatory', 'anxious',
    'apologetic', 'awed', 'bitter', 'breathless', 'calm', 'clinical',
    'commanding', 'concerned', 'confident', 'conversational', 'curious',
    'defensive', 'desperate', 'detached', 'dismissive', 'dry', 'emphatic',
    'excited', 'explaining', 'focused', 'formal', 'frustrated', 'gentle',
    'grave', 'hesitant', 'hopeful', 'horrified', 'hushed', 'impatient',
    'incredulous', 'insisting', 'ironic', 'matter-of-fact', 'measured',
    'menacing', 'ominous', 'panicked', 'persuasive', 'playful', 'pleading',
    'precise', 'proud', 'questioning', 'reassuring', 'reflective', 'regretful',
    'relieved', 'resigned', 'resolute', 'restrained', 'sarcastic', 'serious',
    'shocked', 'skeptical', 'sorrowful', 'tense', 'uncertain', 'urgent',
    'warm', 'weary',
]
TAG_SET = set(CANONICAL_TAGS)

FEMALE_VOICES = [
    ('Alice', 'Xb7hH8MSUJpSbSDYk0k2'),
    ('Lily', 'pFZP5JQG7iQjIQuC4Bku'),
    ('Laura', 'FGY2WhTYpPnrIDTdsKH5'),
    ('Bella', 'hpp4J3VqNfWAUOO0d1Us'),
    ('Matilda', 'XrExE9yKIg1WjnnlVkGX'),
    ('Jessica', 'cgSgspJ2msm6clMCkdW9'),
]
MALE_VOICES = [
    ('Brian', 'nPczCjzI2devNBz1zQrb'),
    ('Will', 'bIHbv24MWmeRgasZH58o'),
    ('Roger', 'CwhRBWXzGAHq8TQ4Fs17'),
    ('Daniel', 'onwK4e9ZLuTAKqWW03F9'),
    ('Charlie', 'IKne3meq5aSn9XLyUdCD'),
    ('Harry', 'SOYHLrjzK2X1ezoPC6cr'),
    ('Adam', 'pNInz6obpgDQGcFmaJgB'),
    ('Eric', 'cjVigY5qzO86Huf0OWal'),
    ('Bill', 'pqHfZKP75CvOlQylNhV4'),
    ('Chris', 'iP95p4xoKVk53GoZ742B'),
    ('Callum', 'N2lVS1w4EtoT3dr4eOWO'),
    ('Liam', 'TX3LPaxmHKxFdv7VOQHJ'),
]
NARRATOR_VOICE = ('Sarah', 'EXAVITQu4vr4xnSDxMaL')

# Explicit ElevenLabs casting for the leading roles. Secondary roles rotate
# through the gender pools below; no source voice settings are involved.
CAST_OVERRIDES = {
    'ДИКТОР': NARRATOR_VOICE,
    'ЯЛДА': ('Alice', 'Xb7hH8MSUJpSbSDYk0k2'),
    'ТУЛЛИЯ': ('Matilda', 'XrExE9yKIg1WjnnlVkGX'),
    'БЕНЕДЕТТА': ('Jessica', 'cgSgspJ2msm6clMCkdW9'),
    'ФАТИМА': ('Lily', 'pFZP5JQG7iQjIQuC4Bku'),
    'ДАРИЯ': ('Laura', 'FGY2WhTYpPnrIDTdsKH5'),
    'ЛИДИЯ': ('Bella', 'hpp4J3VqNfWAUOO0d1Us'),
    'ЛЮЦИЯ': ('Jessica', 'cgSgspJ2msm6clMCkdW9'),
    'ПАЛЛАДИЯ': ('Matilda', 'XrExE9yKIg1WjnnlVkGX'),
    'ЕВСЕБИО': ('Brian', 'nPczCjzI2devNBz1zQrb'),
    'НИНО': ('Daniel', 'onwK4e9ZLuTAKqWW03F9'),
    'ВИТО': ('Will', 'bIHbv24MWmeRgasZH58o'),
    'ФРИДО': ('Adam', 'pNInz6obpgDQGcFmaJgB'),
    'ДЖОРДЖО': ('Chris', 'iP95p4xoKVk53GoZ742B'),
    'ДЖУСТО': ('Eric', 'cjVigY5qzO86Huf0OWal'),
    'КОРНЕЛИО': ('Roger', 'CwhRBWXzGAHq8TQ4Fs17'),
    'ФУЛЬВИО': ('Charlie', 'IKne3meq5aSn9XLyUdCD'),
    'НЕРЕО': ('Harry', 'SOYHLrjzK2X1ezoPC6cr'),
    'ЛАВИНИО': ('Callum', 'N2lVS1w4EtoT3dr4eOWO'),
    'ДАРИО': ('Daniel', 'onwK4e9ZLuTAKqWW03F9'),
    'СЕРЖАНТ': ('Charlie', 'IKne3meq5aSn9XLyUdCD'),
    'ПАОЛО': ('Will', 'bIHbv24MWmeRgasZH58o'),
    'ЛЮДОВИКО': ('Bill', 'pqHfZKP75CvOlQylNhV4'),
}

SPEECH_VERBS = re.compile(
    r'(сказ|спрос|ответ|замет|пробормот|прошепт|крикн|воскликн|добав|'
    r'продолж|возраз|усмехн|вздохн|фыркн|рявкн|проворча|пробурча|объясн|'
    r'поясн|уточн|призна|соглас|возмут|настаив|предлож|попроси|приказ|'
    r'шепн|бормот|отрез|брякн|выпал|произн|говори|сказал|сказала|'
    r'спросил|спросила|ответил|ответила|добавил|добавила|заметила|заметил)',
    re.IGNORECASE,
)
VERB_TAGS = [
    (re.compile(r'спрос'), ['questioning']),
    (re.compile(r'ответ'), ['conversational']),
    (re.compile(r'возраз'), ['defensive']),
    (re.compile(r'крикн|рявкн'), ['angry', 'urgent']),
    (re.compile(r'прошепт|шепн'), ['hushed']),
    (re.compile(r'пробормот|бормот'), ['hesitant']),
    (re.compile(r'усмехн'), ['amused', 'dry']),
    (re.compile(r'вздохн'), ['weary']),
    (re.compile(r'фыркн'), ['dismissive']),
    (re.compile(r'проворча|пробурча'), ['frustrated']),
    (re.compile(r'объясн|поясн|уточн'), ['explaining']),
    (re.compile(r'приказ'), ['commanding']),
    (re.compile(r'попроси'), ['pleading']),
    (re.compile(r'предлож'), ['persuasive']),
    (re.compile(r'призна'), ['apologetic', 'regretful']),
    (re.compile(r'отрез'), ['resolute']),
    (re.compile(r'воскликн'), ['excited', 'emphatic']),
    (re.compile(r'выпал'), ['urgent']),
    (re.compile(r'замет'), ['dry']),
]

MANNER_WORDS = {
    'язвительно': 'sarcastic', 'саркастически': 'sarcastic',
    'насмешливо': 'amused', 'иронично': 'ironic', 'иронически': 'ironic',
    'презрительно': 'dismissive', 'высокомерно': 'dismissive',
    'сухо': 'dry', 'холодно': 'detached', 'бесстрастно': 'clinical',
    'резко': 'impatient', 'тихо': 'hushed', 'шёпотом': 'hushed', 'шепотом': 'hushed',
    'громко': 'emphatic', 'крикнул': 'angry', 'крикнула': 'angry',
    'прошептал': 'hushed', 'прошептала': 'hushed',
    'пробормотал': 'hesitant', 'пробормотала': 'hesitant',
    'вздохнул': 'weary', 'вздохнула': 'weary', 'устало': 'weary',
    'весело': 'amused', 'радостно': 'excited', 'печально': 'sorrowful',
    'мрачно': 'grave', 'испуганно': 'alarmed', 'встревоженно': 'concerned',
    'спокойно': 'calm', 'твёрдо': 'resolute', 'твердо': 'resolute',
    'уверенно': 'confident', 'неуверенно': 'uncertain', 'мягко': 'gentle',
    'тепло': 'warm', 'ласково': 'warm', 'раздражённо': 'frustrated',
    'раздраженно': 'frustrated', 'зло': 'angry', 'умоляюще': 'pleading',
    'торжествующе': 'proud', 'обречённо': 'resigned', 'обреченно': 'resigned',
    'удивлённо': 'incredulous', 'удивленно': 'incredulous',
    'озадаченно': 'uncertain', 'скептически': 'skeptical',
    'одобрительно': 'warm', 'недоверчиво': 'skeptical', 'понимающе': 'calm',
    'укоризненно': 'accusing', 'вызывающе': 'confident', 'робко': 'hesitant',
    'смущённо': 'hesitant', 'смущенно': 'hesitant', 'горько': 'bitter',
    'восторженно': 'excited', 'панически': 'panicked', 'яростно': 'angry',
    'угрожающе': 'menacing', 'приказным': 'commanding',
    'сдавленно': 'breathless', 'дрожащим': 'tense', 'ровным': 'measured',
    'задумчиво': 'reflective', 'рассеянно': 'reflective',
    'торопливо': 'impatient', 'медленно': 'measured', 'сдержанно': 'restrained',
    'серьёзно': 'serious', 'серьезно': 'serious', 'вкрадчиво': 'menacing',
}

EMOTION_CUES = [
    (re.compile(r'\b(страх|боязн|испуг|тревог|паник|ужас|кошмар|опасн|угроз|риск)', re.I), ('anxious', 'concerned')),
    (re.compile(r'\b(гнев|ярост|ненавид|раздраж|возмущ|злоб|бешенств)', re.I), ('angry', 'frustrated')),
    (re.compile(r'\b(печал|горе|груст|боль\b|болезн|болит|болел|больно|плач|слёз|слез|сожал|утрат|тоск|отчаян)', re.I), ('sorrowful', 'regretful')),
    (re.compile(r'\b(радост|весел|счаст|улыб|смех|восторг|ликова)', re.I), ('excited', 'amused')),
    (re.compile(r'\b(удив|изум|пораж|неожидан|внезап)', re.I), ('shocked', 'incredulous')),
    (re.compile(r'\b(ирон|сарказ|язвит|насмеш|усмех|съязв)', re.I), ('ironic', 'dry')),
    (re.compile(r'\b(реши|твёрд|тверд|уверен|настаив|приказ|команд)', re.I), ('resolute', 'commanding')),
    (re.compile(r'\b(может|возможно|наверн|кажет|не знаю|сомнева|вряд ли)', re.I), ('uncertain', 'hesitant')),
    (re.compile(r'\b(проси|умоля|пожалуйста)', re.I), ('pleading',)),
    (re.compile(r'\b(беспоко|волну|забот|тревог)', re.I), ('concerned',)),
    (re.compile(r'\b(устал|утом|измуч|вздох)', re.I), ('weary', 'resigned')),
    (re.compile(r'\b(отвращ|презр|брезг)', re.I), ('dismissive', 'detached')),
    (re.compile(r'\b(горд|торжеств)', re.I), ('proud',)),
    (re.compile(r'\b(надежд|верю|верь)', re.I), ('hopeful',)),
    (re.compile(r'\b(спокой|ровн|тих)', re.I), ('calm', 'restrained')),
    (re.compile(r'\b(быстр|срочн|скорее|немедленно|сейчас же)', re.I), ('urgent',)),
    (re.compile(r'\b(угрож|зловещ|мрачн)', re.I), ('menacing', 'ominous')),
]
SCIENCE = re.compile(
    r'(формул|уравнен|спектр|частот|энерг|скорост|масс[аы]|атом|электрон|'
    r'фотон|кварк|гравитац|орбит|вектор|тензор|координат|измерен|эксперимент|'
    r'температур|давлен|химическ|реакц|кристалл|линз|телескоп|микроскоп|'
    r'прибор|расчёт|расчет|вычисл|теорем|констант|импульс|ускорен|плотност|'
    r'молекул|ядро|излучен|поляризац|интерференц|оптик|геометри|физик)', re.I)
AWE = re.compile(
    r'(вселенн|звёзд|звезд|галактик|космос|бесконечн|небес|планет|солнц|'
    r'\bсвет|тьм|простор|чудо|красот|горизонт)', re.I)
DANGER = re.compile(
    r'(взрыв|удар|огон|пожар|смерт|кров|опасн|угроз|катастроф|авар|бунт|'
    r'погон|стрел|ранен|крик|бег|рухн|схват|драк)', re.I)

DIRECTIONS = {
    'measured': 'Ровно и ясно, без нажима; держать спокойный повествовательный темп.',
    'matter-of-fact': 'Сухо и по делу, без лишней выразительности.',
    'reflective': 'Задумчиво, с внутренним вниманием; не торопить фразу.',
    'precise': 'Чётко и точно, как в научном объяснении; слегка замедлить на терминах.',
    'explaining': 'Объясняющим тоном, помогая слушателю следить за мыслью.',
    'grave': 'Сдержанно и тяжело; чувствуется вес происходящего.',
    'ominous': 'Тихо и мрачно, с предчувствием угрозы.',
    'menacing': 'С угрозой, тихо и жёстко.',
    'tense': 'Напряжённо, сдерживая темп; паузы перед поворотами.',
    'urgent': 'Быстрее и настойчивее, без суеты.',
    'alarmed': 'С тревогой, чуть выше и быстрее обычного.',
    'anxious': 'Взволнованно, с дрожащей сдержанностью.',
    'concerned': 'С заботливой тревогой, мягко, но не расслабленно.',
    'angry': 'Жёстко и громче, с нажимом, но не в крик.',
    'frustrated': 'С раздражением, короткими фразами.',
    'sorrowful': 'Печально, медленно, с горечью.',
    'regretful': 'С сожалением, тише.',
    'weary': 'Устало, с паузами, будто силы на исходе.',
    'resigned': 'Обречённо и ровно, без борьбы в голосе.',
    'bitter': 'С горькой усмешкой, сухо.',
    'desperate': 'Отчаянно, на пределе, но без паники.',
    'panicked': 'Панически, сбивчиво, быстрее.',
    'horrified': 'С ужасом, сдавленно.',
    'shocked': 'Ошеломлённо, с короткой паузой.',
    'incredulous': 'С недоверием, поднимая интонацию.',
    'skeptical': 'Скептически, с лёгкой усмешкой.',
    'dry': 'Сухо, без эмоциональной окраски.',
    'sarcastic': 'С сарказмом, подчёркнуто ровно.',
    'ironic': 'С иронией, не переигрывая.',
    'amused': 'С усмешкой, живо.',
    'playful': 'Игриво, легко.',
    'warm': 'Тепло, по-человечески.',
    'gentle': 'Мягко, бережно.',
    'calm': 'Спокойно, ровно.',
    'restrained': 'Сдержанно, без нажима.',
    'confident': 'Уверенно, с опорой.',
    'resolute': 'Твёрдо, без колебаний.',
    'commanding': 'Командно, чётко, с нажимом.',
    'emphatic': 'С нажимом на ключевых словах.',
    'formal': 'Торжественно и церемонно.',
    'anticipatory': 'С предчувствием, чуть медленнее.',
    'curious': 'С искренним интересом.',
    'questioning': 'Вопросительно, с подъёмом к концу.',
    'uncertain': 'Неуверенно, с паузами.',
    'hesitant': 'Запинаясь, с паузами.',
    'hushed': 'Тихо, почти шёпотом.',
    'breathless': 'Сбивая дыхание, быстро.',
    'pleading': 'Умоляюще, мягко.',
    'persuasive': 'Убедительно, с логическим нажимом.',
    'reassuring': 'Успокаивающе, тепло.',
    'apologetic': 'С извинением, мягко.',
    'hopeful': 'С надеждой, светлее.',
    'relieved': 'С облегчением, выдохом.',
    'proud': 'С гордостью, чуть выше.',
    'excited': 'Восторженно, быстрее.',
    'awed': 'С благоговением, медленно.',
    'detached': 'Отстранённо, холодно.',
    'clinical': 'Клинически сухо, как протокол.',
    'dismissive': 'Пренебрежительно, коротко.',
    'accusing': 'С укором, прямо.',
    'defensive': 'Оправдываясь, с нажимом.',
    'impatient': 'Нетерпеливо, быстрее.',
    'serious': 'Серьёзно, без улыбки.',
    'focused': 'Собранно, без отвлечений.',
    'insisting': 'Настойчиво, с нажимом.',
    'conversational': 'Разговорно, естественно.',
}
SECONDARY = {
    'ominous': 'С ощущением угрозы.', 'grave': 'С тяжестью в голосе.',
    'tense': 'Не отпускать напряжение.', 'reflective': 'Не торопить образ.',
    'awed': 'Дать чуду прозвучать.', 'dry': 'С лёгкой усмешкой.',
    'skeptical': 'С ноткой сомнения.', 'urgent': 'Чуть быстрее.',
    'alarmed': 'С нарастающей тревогой.', 'measured': 'Держать ровный темп.',
    'matter-of-fact': 'Излагать по существу.', 'precise': 'Точно на терминах.',
}


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def convert_stress(text: str) -> str:
    """Move existing +vowel markers to vowel+U+0301; never infer stresses."""
    return re.sub(r'\+([' + VOWELS + r'])', lambda m: m.group(1) + ACUTE, text)


def sentence_spans(text: str):
    """Conservative sentence cuts; keep exact spans including separators."""
    cuts = [0]
    for match in re.finditer(r'[.!?…]+[»”")\]]*\s+(?=[А-ЯЁA-Z0-9«“])', text):
        if re.search(r'(?:^|\s)[А-ЯЁA-Z]\.$', text[:match.start() + 1]):
            continue
        cuts.append(match.end())
    cuts.append(len(text))
    return [(a, b, text[a:b]) for a, b in zip(cuts, cuts[1:]) if b > a]


def parse_cast_md(path: Path):
    rows = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.startswith('|') or '---' in line:
            continue
        cells = [c.strip() for c in line.strip('|').split('|')]
        if not cells or cells[0] == 'Роль' or len(cells) < 6:
            continue
        role, gender, replies, chapters, _source_voice, description = cells[:6]
        rows[role] = {
            'gender': 'f' if gender in ('ж', 'f') else 'm',
            'replies': int(replies) if replies.isdigit() else 0,
            'chapters': int(chapters) if chapters.isdigit() else 0,
            'description': description,
        }
    return rows


def assign_voices(cast: dict):
    usage = collections.Counter()
    result = {}
    ordered = sorted(cast, key=lambda r: (-cast[r]['replies'], r))
    for role in ordered:
        if role in CAST_OVERRIDES:
            name, vid = CAST_OVERRIDES[role]
        else:
            pool = FEMALE_VOICES if cast[role]['gender'] == 'f' else MALE_VOICES
            name, vid = min(pool, key=lambda item: (usage[item[0]], pool.index(item)))
        usage[name] += 1
        result[role] = {
            'speaker': role,
            'voice': name,
            'voice_id': vid,
            'gender': cast[role]['gender'],
            'replies': cast[role]['replies'],
            'chapters': cast[role]['chapters'],
            'description': cast[role]['description'],
        }
    return result


def parse_chapter(path: Path):
    raw = path.read_bytes()
    lines = raw.decode('utf-8').splitlines()
    part_title = lines[0].lstrip('# ').strip() if lines else ''
    gap = DEFAULT_GAP
    segments = []
    blocks = []
    role_corrections = []
    text_corrections = []
    for ln, line in enumerate(lines, 1):
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        if s.startswith('@gap:'):
            gap = float(s.split(':', 1)[1].strip())
            continue
        if s.startswith('@'):
            continue
        m = re.match(r'^([^:]+):\s*(.+)$', s)
        if not m:
            raise ValueError(f'{path.name}:{ln}: unparsed line: {s[:100]}')
        role, original = m.group(1).strip(), m.group(2).strip()
        for old, new in TEXT_FIXES.get((path.name, ln), []):
            if old in original:
                original = original.replace(old, new)
                text_corrections.append({'line': ln, 'from': old, 'to': new,
                                         'reason': 'all-caps spelling caused letter-by-letter reading'})
        for old, new in STRESS_FIXES.get((path.name, ln), []):
            if old in original:
                original = original.replace(old, new)
                text_corrections.append({
                    'line': ln, 'from': old, 'to': new,
                    'reason': 'stress correction from listening review',
                })
        fixed = ROLE_FIXES.get((path.name, ln))
        if fixed and fixed != role:
            role_corrections.append({'line': ln, 'from': role, 'to': fixed,
                                     'reason': 'male Dario mislabeled as female Daria in source'})
            role = fixed
        spoken = convert_stress(original)
        block_id = len(blocks) + 1
        spans = sentence_spans(spoken)
        first_id = len(segments) + 1
        for n, (a, b, fragment) in enumerate(spans):
            segments.append({
                'id': len(segments) + 1,
                'role': role,
                'spoken_text': fragment.strip(),
                'source_block': block_id,
                'source_line': ln,
                'source_span': [a, b],
                'source_fragment': fragment,
                'gap_after': gap if n == len(spans) - 1 else 0.0,
            })
        blocks.append({
            'id': block_id, 'role': role, 'source_line': ln,
            'original': original, 'spoken': spoken,
            'segment_ids': list(range(first_id, len(segments) + 1)),
        })
    return {
        'path': path,
        'raw': raw,
        'source_sha256': hashlib.sha256(raw).hexdigest(),
        'role_corrections': role_corrections,
        'text_corrections': text_corrections,
        'part_title': part_title,
        'default_gap': gap,
        'blocks': blocks,
        'segments': segments,
    }


def annotation_context(ch: dict):
    """Find narrator attributions and map their manner tags to adjacent dialogue."""
    targets = collections.defaultdict(set)
    attributions = {}
    for block in ch['blocks']:
        if block['role'] != 'ДИКТОР':
            continue
        text = block['spoken'].strip()
        if len(text) > 300 or not SPEECH_VERBS.search(text):
            continue
        is_attr = text[:1].islower() or bool(re.match(
            r'(сказал|сказала|спросил|спросила|ответил|ответила|заметил|заметила|'
            r'добавил|добавила|прошептал|прошептала|крикнул|крикнула|возразил|'
            r'возразила|усмехнулся|усмехнулась|вздохнул|вздохнула)', text))
        if not is_attr:
            continue
        tags = []
        low = text.lower()
        for pattern, values in VERB_TAGS:
            if pattern.search(low):
                for value in values:
                    if value not in tags:
                        tags.append(value)
        for word, tag in MANNER_WORDS.items():
            if word in low and tag not in tags:
                tags.append(tag)
        attributions[block['id']] = tags
        target = None
        if text.rstrip().endswith(':'):
            for nxt in ch['blocks']:
                if nxt['id'] > block['id'] and nxt['role'] != 'ДИКТОР':
                    target = nxt['id']
                    break
        else:
            prev = [b for b in ch['blocks']
                    if b['id'] < block['id'] and b['role'] != 'ДИКТОР']
            if prev:
                target = prev[-1]['id']
        if target:
            targets[target].update(tags)
    return attributions, targets


def add(tags, values):
    for value in values:
        if value in TAG_SET and value not in tags:
            tags.append(value)


def annotate_segment(ch: dict, seg: dict, ctx) -> tuple[list[str], str]:
    attributions, targets = ctx
    text = seg['spoken_text']
    low = text.lower()
    tags: list[str] = []
    is_attr = seg['source_block'] in attributions
    is_narrator = seg['role'] == 'ДИКТОР'

    add(tags, sorted(targets.get(seg['source_block'], [])))

    if is_attr:
        add(tags, ['measured'])
        return tags[:2], 'Обозначить манеру речи; не изображать её.'

    first_blocks = {b['id'] for b in ch['blocks'][:2]}
    if is_narrator and seg['source_block'] in first_blocks:
        add(tags, ['formal', 'anticipatory'])

    if '?' in text:
        add(tags, ['questioning'])
        add(tags, ['curious'] if re.search(r'\b(почему|как|что|где|когда|кто|зачем)\b', low)
            else ['uncertain'])
    if '!' in text:
        add(tags, ['emphatic'])
        if re.search(r'\b(иди|смотри|беги|стой|дай|возьми|помоги|прекрати|хватит|молчи|уходи|быстрее|скорее)\b', low):
            add(tags, ['commanding'])
    if '…' in text or '...' in text:
        add(tags, ['hesitant'] if not is_narrator else ['reflective'])

    if not is_narrator:
        for pattern, values in EMOTION_CUES:
            if pattern.search(text):
                add(tags, list(values))
                break

    if is_narrator:
        if not tags:
            if SCIENCE.search(text):
                add(tags, ['precise', 'explaining'])
            elif DANGER.search(text):
                add(tags, ['tense', 'grave'])
            elif re.search(r'(гнев|ярост|раздраж|страх|ужас|паник|тревог|отчаян|печал|горе)', low):
                add(tags, ['grave', 'tense'])
            elif AWE.search(text) and len(text) > 80:
                add(tags, ['awed', 'reflective'])
            elif len(text) > 220:
                add(tags, ['measured', 'reflective'])
            else:
                add(tags, ['measured', 'matter-of-fact'])
        elif len(tags) == 1:
            add(tags, ['measured'])
    else:
        if not tags:
            add(tags, ['conversational'])
        if len(tags) == 1:
            if len(text) < 24:
                add(tags, ['dry'])
            elif SCIENCE.search(text) and len(text) > 120:
                add(tags, ['explaining'])
            else:
                add(tags, ['conversational'])

    tags = [t for t in tags if t in TAG_SET][:2]
    if not tags:
        tags = ['measured' if is_narrator else 'conversational']
    direction = DIRECTIONS.get(tags[0], DIRECTIONS['measured'])
    if len(tags) > 1 and tags[1] in SECONDARY and tags[1] != 'measured':
        direction = direction + ' ' + SECONDARY[tags[1]]
    return tags, direction


def write_human(ch: dict, ch_num: int, segments: list, out: Path, reviewed=False):
    state = ('**Снимок сценария ElevenLabs. Интонация прошла полную вычитку по тексту; '
             'синтез не запускался.**' if reviewed else
             '**Черновой снимок сценария ElevenLabs. Интонация сгенерирована контекстными '
             'правилами и требует вычитки; синтез не запускался.**')
    lines = [
        f'# Заводная ракета / Clockwork Rocket — {VERSION} — часть {ch_num:02}',
        '',
        state,
        '',
        'Ударения перенесены из зафиксированного исходника. Ремарки в цитатах не '
        'озвучивать. В движок отправляется только поле text из JSON, а не весь документ.',
        '',
        f'Исходник: {ch["path"].name}, SHA-256 {ch["source_sha256"]}.',
        '',
        '---',
        '',
    ]
    for seg in segments:
        tag_text = ' '.join(f'[{t}]' for t in seg['tags'])
        lines.append(f'> {seg["id"]:04d} **{seg["role"]}** · {tag_text} /{seg["direction"]}/')
        lines.append('')
        lines.append(seg['spoken_text'])
        lines.append('')
    folder = out / 'chapters' / f'ch{ch_num:02}'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'human.md').write_text('\n'.join(lines), encoding='utf-8')


def expand_review(reviewed, roles):
    """Validate reviewed ranges and expand them to per-segment tags/direction."""
    if not reviewed:
        raise ValueError('empty review')
    ranges = reviewed.get('ranges')
    if not isinstance(ranges, list) or not ranges:
        raise ValueError('review ranges must be a non-empty list')
    n = len(roles)
    tags_by_id, direction_by_id = {}, {}
    expected = 1
    for item in ranges:
        try:
            start, end = int(item['start']), int(item['end'])
            tags = item['tags']
            direction = str(item['direction']).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f'malformed range: {item!r}') from exc
        if start != expected or end < start or end > n:
            raise ValueError(f'range {start}-{end} breaks coverage at {expected}')
        if any(not isinstance(t, str) or t not in TAG_SET for t in tags):
            raise ValueError(f'range {start}-{end}: unknown tag')
        if not 1 <= len(tags) <= 2:
            raise ValueError(f'range {start}-{end}: need 1-2 tags')
        if len(set(tags)) != len(tags):
            raise ValueError(f'range {start}-{end}: duplicate tags')
        if not 10 <= len(direction) <= 400:
            raise ValueError(f'range {start}-{end}: direction length {len(direction)}')
        if len(set(roles[start - 1:end])) != 1:
            raise ValueError(f'range {start}-{end}: crosses a role change')
        for i in range(start, end + 1):
            tags_by_id[i] = tags
            direction_by_id[i] = direction
        expected = end + 1
    if expected != n + 1:
        raise ValueError(f'review covers {expected - 1} of {n} phrases')
    return tags_by_id, direction_by_id


def build_chapter(ch: dict, cast: dict, out: Path, reviewed=None):
    reviewed_tags, reviewed_dirs = ((None, None) if reviewed is None
                                    else expand_review(reviewed, [s['role'] for s in ch['segments']]))
    ctx = None if reviewed is not None else annotation_context(ch)
    segments = []
    for seg in ch['segments']:
        if reviewed is not None:
            tags = reviewed_tags[seg['id']]
            direction = reviewed_dirs[seg['id']]
        else:
            tags, direction = annotate_segment(ch, seg, ctx)
        row = dict(seg)
        row['text'] = ' '.join(f'[{t}]' for t in tags) + ' ' + seg['spoken_text']
        row['tags'] = tags
        row['direction'] = direction
        segments.append(row)

    ch_num = int(re.search(r'ch(\d+)', ch['path'].name)[1])
    script = {
        'format': 'Per-role TTS segments; send only each text value to the engine, not the entire JSON file',
        'version': VERSION,
        'chapter': ch_num,
        'model_id': 'eleven_v4',
        'language_code': 'ru',
        'synthesis_status': 'NOT_RUN_SCRIPT_ONLY',
        'synthesis_allowed': False,
        'voice_assignment': 'DRAFT: generated cast; approve before synthesis',
        'intonation_review': ('FULL_CONTEXTUAL_REVIEW' if reviewed is not None
                              else 'GENERATED_RULE_BASED_FIRST_PASS_NEEDS_HUMAN_REVIEW'),
        'source': {
            'path': f'../clockwork-rocket-roles_full/{ch["path"].name}',
            'sha256': ch['source_sha256'],
        },
        'roles': {r: r for r in sorted({s['role'] for s in segments})},
        'role_corrections': ch.get('role_corrections', []),
        'text_corrections': ch.get('text_corrections', []),
        'default_gap': ch['default_gap'],
        'segments': segments,
    }
    write_json(out / 'chapters' / f'ch{ch_num:02}' / 'script.json', script)
    intonation = {
        'chapter': ch_num,
        'source_sha256': ch['source_sha256'],
        'review_method': ('full_contextual_review' if reviewed is not None
                          else 'generated_rule_based_first_pass'),
        'generated': reviewed is None,
        'segments': [{'id': s['id'], 'tags': s['tags'], 'direction': s['direction']}
                     for s in segments],
    }
    if reviewed is not None:
        intonation['ranges'] = reviewed['ranges']
    write_json(out / 'chapters' / f'ch{ch_num:02}' / 'intonation.json', intonation)
    write_human(ch, ch_num, segments, out, reviewed=reviewed is not None)
    return script, segments


def write_cast_md(cast: dict, out: Path):
    rows = sorted(cast.values(), key=lambda r: (-r['replies'], r['speaker']))
    lines = [
        '# Заводная ракета — каст ElevenLabs v2EL',
        '',
        'Каст назначен отдельно для ElevenLabs: ведущие роли получают отдельные '
        'голоса, второстепенные могут делить голос. Это черновой каст; перед '
        'синтезом его нужно утвердить.',
        '',
        '| Роль | Пол | Реплик | Голос | voice_id | Кто |',
        '|---|---|---:|---|---|---|',
    ]
    for r in rows:
        lines.append(f'| {r["speaker"]} | {r["gender"]} | {r["replies"]} | {r["voice"]} | '
                     f'{r["voice_id"]} | {r["description"]} |')
    (out / 'CAST.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def write_readme(chapters, total_segments, total_chars, cast, out: Path, reviewed=False):
    state = ('**Интонация прошла полную вычитку по тексту. Синтез не запускался.**' if reviewed
             else '**Черновая генерация сценариев озвучки. Синтез не запускался.**')
    limitation = ('**Теги и ремарки вычитаны по контексту вручную.** '
                  'Перед синтезом стоит ещё раз проверить каст и выборочные сцены. '
                  'Никакой ASR или прослушивания ещё не было.' if reviewed else
                  '**Интонация сгенерирована контекстными правилами, а не вычитана человеком.**\n'
                  'Это первый проход: теги и ремарки нужно прочитать и поправить перед синтезом.\n'
                  'Поля intonation_review и review_method говорят об этом прямо. Никакой ASR\n'
                  'или прослушивания ещё не было.')
    text = f'''# Заводная ракета / Clockwork Rocket — ElevenLabs {VERSION}

{state}

Это отдельная редакция на ElevenLabs: существующие аудио и видео не заменены.
24 главы разобраны на {total_segments} фраз ({total_chars} символов); для каждой
главы есть человекочитаемый chapters/chNN/human.md, машинный
chapters/chNN/script.json и разметка chapters/chNN/intonation.json.

## Что сделано

- Все 24 исходных файла books/clockwork-rocket-roles_full/roles_full-chNN.md
  использованы как источник текста; их SHA-256 зафиксированы в манифесте.
- Существующие ударения +гласная переведены в гласная + U+0301; новые
  ударения не придумывались, буквы не менялись. Буква ё сохранена.
- Каждая реплика разрезана на фразы по границам предложений; пауза 0,5 с
  сохраняется на границе исходной реплики, внутри реплики новой паузы нет.
- Для каждой фразы назначены 1–2 тега подачи из канонического словаря
  (66 тегов) и русская режиссёрская ремарка.
- Каст ElevenLabs назначен отдельно для этой книги: ведущие роли — отдельные
  голоса, второстепенные могут делить голос. Таблица — в CAST.md.

## Важное ограничение

{limitation}

## Файлы

- chapters/chNN/human.md — сценарий для чтения: номер, роль, теги, ремарка,
  затем текст с ударениями.
- chapters/chNN/script.json — вход синтеза: в TTS передаётся только
  segments[].text.
- chapters/chNN/intonation.json — отдельная разметка, пригодная для повторной сборки.
- cast.json / CAST.md — голоса.
- manifest.json — главы, хеши, объёмы.
- tag-vocabulary.json — канонические теги.

## Пересборка

    python3 src/clockwork_rocket_elevenlabs.py build
    python3 src/clockwork_rocket_elevenlabs.py validate

Скрипт не содержит сетевых вызовов, ключей, TTS и ffmpeg.
'''
    (out / 'README.md').write_text(text, encoding='utf-8')


def build():
    paths = sorted(SOURCE.glob('roles_full-ch*.md'))
    if len(paths) != CHAPTERS:
        raise ValueError(f'Expected {CHAPTERS} chapters, found {len(paths)}')
    cast_md = parse_cast_md(SOURCE / 'cast.md')
    chapters = [parse_chapter(p) for p in paths]
    source_roles = {s['role'] for ch in chapters for s in ch['segments']}
    missing = sorted(source_roles - set(cast_md))
    if missing:
        raise ValueError(f'Roles missing from cast.md: {missing}')
    cast = assign_voices(cast_md)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    stale_source = OUTPUT / 'source'
    if stale_source.is_dir():
        for item in stale_source.iterdir():
            item.unlink()
        stale_source.rmdir()
    chapter_rows = []
    total_segments = 0
    total_chars = 0
    stress_marks = 0
    for ch in chapters:
        ch_num = int(re.search(r'ch(\d+)', ch['path'].name)[1])
        _, segments = build_chapter(ch, cast, OUTPUT)
        total_segments += len(segments)
        total_chars += sum(len(s['spoken_text']) for s in segments)
        stress_marks += sum(s['spoken_text'].count(ACUTE) for s in segments)
        chapter_rows.append({
            'chapter': ch_num,
            'part': ch['part_title'],
            'source': ch['path'].name,
            'source_sha256': ch['source_sha256'],
            'source_blocks': len(ch['blocks']),
            'phrases': len(segments),
            'characters': sum(len(s['spoken_text']) for s in segments),
            'roles': sorted({s['role'] for s in segments}),
            'role_corrections': ch.get('role_corrections', []),
        })

    write_json(OUTPUT / 'cast.json', cast)
    write_json(OUTPUT / 'tag-vocabulary.json', {
        'description': 'Canonical ElevenLabs delivery tags used by the generated v2EL pass.',
        'tags': CANONICAL_TAGS,
    })
    write_json(OUTPUT / 'manifest.json', {
        'version': VERSION,
        'book': 'clockwork-rocket',
        'engine': 'ElevenLabs',
        'model_id': 'eleven_v4',
        'language_code': 'ru',
        'chapters': len(chapters),
        'phrases': total_segments,
        'source_blocks': sum(len(c['blocks']) for c in chapters),
        'characters': total_chars,
        'stress_marks': stress_marks,
        'roles': len(cast),
        'synthesis_allowed': False,
        'intonation_review': 'GENERATED_RULE_BASED_FIRST_PASS_NEEDS_HUMAN_REVIEW',
        'role_corrections': [dict(item, chapter=row['chapter']) for row in chapter_rows
                             for item in row.get('role_corrections', [])],
        'text_corrections': [dict(item, chapter=row['chapter']) for row in chapter_rows
                             for item in row.get('text_corrections', [])],
        'chapter_list': chapter_rows,
    })
    write_cast_md(cast, OUTPUT)
    write_readme(chapters, total_segments, total_chars, cast, OUTPUT, reviewed=False)
    write_json(OUTPUT / 'source-issues.json', {
        'notes': [
            'Existing +vowel stress markers converted to vowel+U+0301; no new stresses inferred.',
            'Math plus signs not followed by a Cyrillic vowel are left untouched.',
            'The source uses only part numbers; no per-chapter titles were invented.',
            'Source header lines are skipped deliberately.',
        ],
    })
    print(f'built {len(chapters)} chapters, {total_segments} phrases, '
          f'{total_chars} chars, {stress_marks} stress marks')


def validate():
    paths = sorted(SOURCE.glob('roles_full-ch*.md'))
    cast_md = parse_cast_md(SOURCE / 'cast.md')
    errors = []
    total = 0
    for path in paths:
        ch_num = int(re.search(r'ch(\d+)', path.name)[1])
        ch = parse_chapter(path)
        script_path = OUTPUT / 'chapters' / f'ch{ch_num:02}' / 'script.json'
        human_path = OUTPUT / 'chapters' / f'ch{ch_num:02}' / 'human.md'
        if not script_path.is_file() or not human_path.is_file():
            errors.append(f'ch{ch_num:02}: missing output')
            continue
        script = read_json(script_path)
        human = human_path.read_text(encoding='utf-8')
        if script['source']['sha256'] != ch['source_sha256']:
            errors.append(f'ch{ch_num:02}: source hash mismatch')
        if len(script['segments']) != len(ch['segments']):
            errors.append(f'ch{ch_num:02}: segment count differs')
        by_block = collections.defaultdict(list)
        for seg in script['segments']:
            total += 1
            if not set(seg['tags']) <= TAG_SET:
                errors.append(f'ch{ch_num:02} seg {seg["id"]}: unknown tag')
            if not seg['direction'].strip():
                errors.append(f'ch{ch_num:02} seg {seg["id"]}: empty direction')
            if seg['spoken_text'] not in human:
                errors.append(f'ch{ch_num:02} seg {seg["id"]}: missing from human.md')
            if not seg['text'].endswith(seg['spoken_text']):
                errors.append(f'ch{ch_num:02} seg {seg["id"]}: text/tags mismatch')
            by_block[seg['source_block']].append(seg['source_fragment'])
        for block in ch['blocks']:
            rebuilt = ''.join(by_block.get(block['id'], []))
            if rebuilt != block['spoken']:
                errors.append(f'ch{ch_num:02} block {block["id"]}: coverage mismatch')
        for role in {s['role'] for s in script['segments']}:
            if role not in cast_md:
                errors.append(f'ch{ch_num:02}: role {role} absent from cast')
    result = {
        'result': 'PASS' if not errors else 'FAIL',
        'chapters': len(paths),
        'phrases': total,
        'errors': errors[:50],
    }
    write_json(OUTPUT / 'validation.json', result)
    print(json.dumps(result, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


def apply_reviews(review_dir: Path = None):
    if review_dir is not None:
        review_dir = Path(review_dir)
    paths = sorted(SOURCE.glob('roles_full-ch*.md'))
    if len(paths) != CHAPTERS:
        raise ValueError(f'Expected {CHAPTERS} chapters, found {len(paths)}')
    cast_md = parse_cast_md(SOURCE / 'cast.md')
    chapters = [parse_chapter(p) for p in paths]
    cast = assign_voices(cast_md)
    total_segments = 0
    total_chars = 0
    for ch in chapters:
        ch_num = int(re.search(r'ch(\d+)', ch['path'].name)[1])
        path = (review_dir / f'ch{ch_num:02}.json' if review_dir is not None
                else OUTPUT / 'chapters' / f'ch{ch_num:02}' / 'intonation.json')
        if not path.is_file():
            raise FileNotFoundError(f'missing review: {path}')
        reviewed = read_json(path)
        if int(reviewed.get('chapter', 0)) != ch_num:
            raise ValueError(f'{path}: chapter mismatch')
        _, segments = build_chapter(ch, cast, OUTPUT, reviewed=reviewed)
        total_segments += len(segments)
        total_chars += sum(len(s['spoken_text']) for s in segments)
    manifest = read_json(OUTPUT / 'manifest.json')
    manifest['intonation_review'] = 'FULL_CONTEXTUAL_REVIEW'
    manifest['phrases'] = total_segments
    manifest['characters'] = total_chars
    corrections = []
    for ch in chapters:
        ch_num = int(re.search(r'ch(\d+)', ch['path'].name)[1])
        for item in ch.get('role_corrections', []):
            corrections.append(dict(item, chapter=ch_num))
    manifest['role_corrections'] = corrections
    text_corrections = []
    for ch in chapters:
        ch_num = int(re.search(r'ch(\d+)', ch['path'].name)[1])
        for item in ch.get('text_corrections', []):
            text_corrections.append(dict(item, chapter=ch_num))
    manifest['text_corrections'] = text_corrections
    write_json(OUTPUT / 'manifest.json', manifest)
    write_readme(chapters, total_segments, total_chars, cast, OUTPUT, reviewed=True)
    validate()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['build', 'validate', 'apply'])
    parser.add_argument('--review-dir', type=Path, default=None)
    args = parser.parse_args()
    if args.stage == 'build':
        build()
    elif args.stage == 'apply':
        apply_reviews(args.review_dir)
    else:
        validate()
