# Тонкая структура / Fine Structure — v12EL

**Сценарии 42 глав подготовлены; первая глава доставлена. Со 2 декабря разрешена последовательная озвучка остальных глав с commit/push перед API и контролем кредитов. Состояние — в `production.json`, правила — в [SEQUENTIAL.md](SEQUENTIAL.md).**

Автор: Сэм Хьюз (Sam Hughes, qntm). Отдельная редакция проекта; старые SpeechKit-файлы, аудио и видео не заменены.

## Глава 1 — пробная озвучка

- George / `eleven_v4`, русский язык, сохранённые ударения и все теги подачи.
- 71 фраза объединена в 16 исходных блоков; паузы между блоками 0,5 с.
- MP3, 9:04.679, 44,1 кГц, mono, 192 кбит/с; мастеринг −16 LUFS.
- Яндекс Диск: `/Juno/fine structure A12EL/01 - Зрелище на грани фантастики.mp3`. Размер и SHA-256 проверены через API Диска.
- Полное декодирование и распознавание финального MP3; повторов/пропусков фраз не обнаружено. ASR не доказывает правильность всех ударений; полное прослушивание пользователем ещё впереди.
- Воспроизводимый запуск и чеки: `production/ch01/`; только явный план с `authorized_chapters:[1]` разрешает синтез. Кеш и аудио — вне Git, `art/fine-structure-elevenlabs/v12EL/ch01/`.

## Что перенесено

- Все 42 текущих файла `fine-structure-roles_full/roles_full-chNN.md`, с сохранением букв, пунктуации, ролей и порядка текста.
- Готовые ударения `+гласная` преобразованы в `гласная + U+0301`; новые ударения автоматически не расставлялись. `ё` сохранена. Inline IPA не используется.
- 10 378 фраз с английскими тегами подачи ElevenLabs и русскими режиссёрскими ремарками. Интонация размечена по контексту, не по ключевым словам. Ремарки — указания для чтения, не добавленные к рассказу события.
- Каждая фраза связана с исходной строкой, блоком и диапазоном символов. Исходные паузы 0,5 с сохранены на границах блоков; между фразами одного блока новая фиксированная пауза не добавлена.
- Человеческий Markdown и машинный JSON порождены из одной разметки.

## Правки подачи (13.12.2026)

- Каждая глава теперь лежит в chapters/chNN/: human.md, script.json, source.json, intonation.json.
- 96 дикторских атрибуций после реплики нейтрализованы; у 19 реплик эмоция перенесена на саму реплику. Список — narrator-emotion-fixes.json.
- Глава 41: раскрытие и.э.ю. перенесено в source, source.json, script.json и human.md; отдельный override и исторические файлы расшифровки удалены.
- Аудио v12EL не пересобиралось: правки только в текстовых сценариях.

## Файлы

- `chapters/chNN/human.md` — сценарий для чтения: номер, роль, теги и ремарка, затем текст с ударениями.
- `chapters/chNN/script.json` — вход ElevenLabs: в TTS передаётся **только `segments[].text`**, а не JSON целиком. `direction`, `role`, номера и provenance не озвучиваются.
- `chapters/chNN/source.json` — промежуточный манифест без интонаций; **не вход синтеза**.
- `chapters/chNN/intonation.json` — самостоятельная смысловая разметка каждой фразы. Сохраняется для повторной сборки; `authored_tags` хранит исходный редакторский вариант.
- `tag-vocabulary.json` — сведение синонимов к 66 понятным подсказкам подачи. Технические характеристики сцены вроде «cosmic» или «sectional» не отправляются как аудиотеги; их смысл остаётся в русских ремарках. Это редакторский словарь, не заявление об официальном списке поддерживаемых тегов ElevenLabs.
- `source/` — побайтовые снимки всех 42 исходников; SHA-256 в манифестах.
- `cast.json` — 62 исходных обозначения ролей и старые настройки SpeechKit для справки. ElevenLabs `voice_id` назначены для всех 62 ролей (21 стандартный голос; второстепенные роли могут делить голос), см. [CAST.md](CAST.md). Старые роли «ГОЛОС»/«РАССКАЗЧИК» не объединены автоматически с другими.
- `normalizations.json` — два явно перечисленных исправления повреждённой служебной разметки ударений.
- `source-issues.json` — найденные особенности исходников; это журнал обнаружения до нормализации, не список потерянных строк.
- `validation.json` — результат проверки полноты, ударений, ролей, пауз и равенства JSON/Markdown.

## Особенности исходника

1. Глава 13: `Прим+ьера` → `Примье́ра`. Знак стоял перед мягким знаком; перенесён на следующую гласную. Буквы сохранены.
2. Глава 37: `+…или` → `…или`. Удалён одиночный служебный плюс перед многоточием; новое ударение не придумано.
3. Глава 20: строка «отвеч+ает Му+ока.» не имела роли. В новой редакции явно отнесена к ДИКТОРУ, а не выброшена и не присоединена к реплике Муоки.
4. Глава 18: реплика ГОЛОС присутствует без назначения старого голоса. Реплика сохранена; ElevenLabs-голос теперь назначен в cast.json.

Оригиналы от этих исправлений не изменены.

## Безопасная повторная сборка (только файлы)

Из корня репозитория, Python 3:

```sh
python src/fine_structure_elevenlabs.py build
python src/fine_structure_elevenlabs.py validate
python -m unittest discover -s src/tests -p 'test_fine_structure_elevenlabs.py' -v
```

Конвертер не содержит сетевых вызовов, доступа к ключам, TTS или ffmpeg. Команда `prepare` повторно снимает исходники и создаёт промежуточные файлы; при изменившихся исходниках интонации нужно пересмотреть — проверка SHA не даст молча применить старые.

## Разрешение на синтез первой главы

1 декабря 2026 Анатолий поручил назначить голоса, озвучить **только главу 1** и выложить MP3 на Яндекс Диск. Это историческое разрешение; со 2 декабря остальные главы разрешены последовательно по правилам SEQUENTIAL.md. Диктор — George, как в «Зомби»; клоны философов не используются.

Поля `synthesis_status`, `voice_assignment`, `audio_verified` в сценарных JSON фиксируют исторический этап конвертации, а не текущее состояние производства. `synthesis_allowed:false` сохраняет запрет неявного запуска всей книги. Актуальный каст — `cast.json`, разрешение и результат конкретного запуска — `production.json` и `production/ch01/`. Текст и ударения сценария не меняются.

## Перед синтезом следующих глав

Голоса назначены; со 2 декабря разрешено продолжение по одной главе, без смены тарифа или покупки кредитов. В JSON `synthesis_allowed: false`, `synthesis_status: NOT_RUN_V12EL_SCRIPT_ONLY`. Модель и язык перенесены из рабочего формата «Зомби»: `eleven_v4`, `ru`. Теги — режиссёрские подсказки; качество их исполнения конкретными голосами пока **не проверялось на слух**. Старый `elevenlabs_video.py` настроен на Zombies: не запускать его с этой книгой как готовый книжный синтезатор без отдельной интеграции.

Разбиение на фразы задаёт интонации, но не требует 10 378 отдельных API-вызовов: будущий синтезатор может объединять соседние фразы одной роли, сохраняя внутренние теги и границы для таймингов. Старые тайминги/субтитры нельзя переносить на новую речь без пересчёта.

## Главы

| № | Сценарий | Машинный файл | Фраз |
|---|---|---|---:|
| 01 | [Читать](chapters/ch01/human.md) | [JSON](chapters/ch01/script.json) | 71 |
| 02 | [Читать](chapters/ch02/human.md) | [JSON](chapters/ch02/script.json) | 410 |
| 03 | [Читать](chapters/ch03/human.md) | [JSON](chapters/ch03/script.json) | 295 |
| 04 | [Читать](chapters/ch04/human.md) | [JSON](chapters/ch04/script.json) | 43 |
| 05 | [Читать](chapters/ch05/human.md) | [JSON](chapters/ch05/script.json) | 277 |
| 06 | [Читать](chapters/ch06/human.md) | [JSON](chapters/ch06/script.json) | 202 |
| 07 | [Читать](chapters/ch07/human.md) | [JSON](chapters/ch07/script.json) | 47 |
| 08 | [Читать](chapters/ch08/human.md) | [JSON](chapters/ch08/script.json) | 165 |
| 09 | [Читать](chapters/ch09/human.md) | [JSON](chapters/ch09/script.json) | 143 |
| 10 | [Читать](chapters/ch10/human.md) | [JSON](chapters/ch10/script.json) | 171 |
| 11 | [Читать](chapters/ch11/human.md) | [JSON](chapters/ch11/script.json) | 154 |
| 12 | [Читать](chapters/ch12/human.md) | [JSON](chapters/ch12/script.json) | 208 |
| 13 | [Читать](chapters/ch13/human.md) | [JSON](chapters/ch13/script.json) | 164 |
| 14 | [Читать](chapters/ch14/human.md) | [JSON](chapters/ch14/script.json) | 126 |
| 15 | [Читать](chapters/ch15/human.md) | [JSON](chapters/ch15/script.json) | 170 |
| 16 | [Читать](chapters/ch16/human.md) | [JSON](chapters/ch16/script.json) | 175 |
| 17 | [Читать](chapters/ch17/human.md) | [JSON](chapters/ch17/script.json) | 245 |
| 18 | [Читать](chapters/ch18/human.md) | [JSON](chapters/ch18/script.json) | 319 |
| 19 | [Читать](chapters/ch19/human.md) | [JSON](chapters/ch19/script.json) | 369 |
| 20 | [Читать](chapters/ch20/human.md) | [JSON](chapters/ch20/script.json) | 512 |
| 21 | [Читать](chapters/ch21/human.md) | [JSON](chapters/ch21/script.json) | 254 |
| 22 | [Читать](chapters/ch22/human.md) | [JSON](chapters/ch22/script.json) | 184 |
| 23 | [Читать](chapters/ch23/human.md) | [JSON](chapters/ch23/script.json) | 98 |
| 24 | [Читать](chapters/ch24/human.md) | [JSON](chapters/ch24/script.json) | 272 |
| 25 | [Читать](chapters/ch25/human.md) | [JSON](chapters/ch25/script.json) | 317 |
| 26 | [Читать](chapters/ch26/human.md) | [JSON](chapters/ch26/script.json) | 167 |
| 27 | [Читать](chapters/ch27/human.md) | [JSON](chapters/ch27/script.json) | 305 |
| 28 | [Читать](chapters/ch28/human.md) | [JSON](chapters/ch28/script.json) | 288 |
| 29 | [Читать](chapters/ch29/human.md) | [JSON](chapters/ch29/script.json) | 370 |
| 30 | [Читать](chapters/ch30/human.md) | [JSON](chapters/ch30/script.json) | 225 |
| 31 | [Читать](chapters/ch31/human.md) | [JSON](chapters/ch31/script.json) | 24 |
| 32 | [Читать](chapters/ch32/human.md) | [JSON](chapters/ch32/script.json) | 25 |
| 33 | [Читать](chapters/ch33/human.md) | [JSON](chapters/ch33/script.json) | 22 |
| 34 | [Читать](chapters/ch34/human.md) | [JSON](chapters/ch34/script.json) | 335 |
| 35 | [Читать](chapters/ch35/human.md) | [JSON](chapters/ch35/script.json) | 101 |
| 36 | [Читать](chapters/ch36/human.md) | [JSON](chapters/ch36/script.json) | 274 |
| 37 | [Читать](chapters/ch37/human.md) | [JSON](chapters/ch37/script.json) | 227 |
| 38 | [Читать](chapters/ch38/human.md) | [JSON](chapters/ch38/script.json) | 183 |
| 39 | [Читать](chapters/ch39/human.md) | [JSON](chapters/ch39/script.json) | 136 |
| 40 | [Читать](chapters/ch40/human.md) | [JSON](chapters/ch40/script.json) | 164 |
| 41 | [Читать](chapters/ch41/human.md) | [JSON](chapters/ch41/script.json) | 463 |
| 42 | [Читать](chapters/ch42/human.md) | [JSON](chapters/ch42/script.json) | 1678 |


## Dec 2 parallel production update
Whole-book parallel narration and subsequent video rebuilding authorized. See [PARALLEL.md](PARALLEL.md) and [video plan](video-rebuild-plan.json). Max two TTS streams, push-before-pay, aggregate credit guard, mandatory ASR review before delivery. No public uploads authorized.
