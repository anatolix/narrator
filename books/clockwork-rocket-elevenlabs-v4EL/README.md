# Заводная ракета / Clockwork Rocket — ElevenLabs v4EL

**Версия v4EL: 423 реплики диктора переведены в [measured], аудио пересобрано. Все 24 главы лежат на Яндекс.Диске.**

Это отдельная редакция; v3EL не заменена. Видео v4EL пока не пересобиралось — на Диске и в YouTube остаются версии v3EL/v2EL.

## Что изменено в v4EL

- 423 реплики ДИКТОРА в 23 главах нормализованы к [measured]: сняты сильные и конфликтные теги (emphatic, excited, commanding, frustrated, incredulous, shocked, urgent, desperate и др.), а также пары вроде dry+warm, dry+emphatic, clinical+horrified, emphatic+matter-of-fact. Отчёт: narrator-tag-audit.md.
- Пересинтезировано 283 чанка / 99 870 символов в 23 главах; неизменённые чанки взяты из кэша v3EL.
- В v4EL вошли все накопленные правки ударений: крупнЕ́е, сложнЕ́е, велЕ́ла, брезЕ́нтом, древЕ́снику и другие.
- Глава 16: тег 0302 изменён с [measured][excited] на [measured]; 0301 Ялды оставлена [warm][emphatic].

## Аудио

- 24 MP3 + 24 SRT, **16:49:32**; MP3 — 1 453 751 291 байт, все 48 файлов — 1 455 548 657 байт.
- gora-occurrences.md — все вхождения «Гора» с контекстом.
- Папка: disk:/Juno/clockwork rocket v4EL; файлы clockwork-rocket-v4EL-chNN.mp3 и .srt.

## Видео

- Видео v4EL собрано для глав 1–23 (глава 24 не пересобиралась, для неё остаётся v3EL): 23 MP4, 1 366 523 343 байт; папка disk:/Juno/clockwork rocket V4EL.
- YouTube: в порядке 15–23, 1–14 заменены главы 15–23 и 1; на главе 2 API вернул uploadLimitExceeded. Главы 2–14 пока остаются v3EL/v2EL, глава 24 — v3EL. Порядок 01–24 сохранён.

## Файлы

- chapters/chNN/human.md — сценарий для чтения.
- chapters/chNN/script.json — вход синтеза: в TTS передаётся segments[].text.
- chapters/chNN/intonation.json — разметка для повторной сборки.
- narrator-tag-audit.md — аудит тегов ДИКТОРА до чистки и отметка о выполненной нормализации.
- audio-production.json — размеры, длительности, хеши.
- cast.json / CAST.md, manifest.json, production.json, tag-vocabulary.json.

## Публикация

- v4EL (аудио) выложена на Яндекс.Диск.
- YouTube и VK Video пока используют v3EL/v2EL; видео v4EL не собиралось.
