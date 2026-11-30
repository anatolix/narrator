# Видео из озвучки ElevenLabs: устройство и восстановление

Исследовано 30 ноября 2026 на «Зомби». Этот документ — точка входа вместо повторного исследования старых скриптов.

## Что было и что используем

- `src/seg_video.py`: старый v8 для 42 глав «Тонкой структуры», жёсткие пути и привязка к индексам SRT. Не запускать неизменённым для другой книги.
- Последняя найденная реализация v11 находилась **вне репозитория**, `scratch/video_v11.py` рабочего пространства. Её существенные решения перенесены в `src/elevenlabs_video.py` и описаны здесь.
- `books/zombies/README-video.md`: команды нового конвейера. `video-project.json`: пути входов. `script-elevenlabs.json`: озвучиваемый текст; `script-human.md`: читаемый сценарий, картинки и точные промпты.

## Раздельные этапы

1. **Импорт кэша**: `import-cache` проверяет текст, каст и старые квитанции. Ключ нового кэша — SHA-256 точного текста (включая теги и ударения), voice ID, модели, языка, настроек и формата. Сам MP3 проверяется по SHA-256. Номера реплик не заменяют ключ содержимого.
2. **Подготовка**: `prepare` использует готовый мастер v3 и точную шкалу времени реплик. Создаёт переносимую папку с `job.json`, `audio.mp3`, `subtitles.srt`, `images/`.
3. **Новая озвучка**, только при изменениях: `synthesize --allow-synthesis` заполняет промахи кэша. Платный запрос требует явного разрешения. Ключ берётся из окружения/внешнего файла, не из Git.
4. **Пересборка аудио**: `assemble` использует только кэш, сохраняет паузы по стабильным ID реплик и заново вычисляет таймлайн и сцены. Удаление ID начала сцены требует правки карты сцен.
5. **Рендер**: немые фрагменты сцен кэшируются по хешу изображения, числу кадров и настройкам. Конкатенация видео + **одна непрерывная аудиодорожка** + отдельная дорожка субтитров.

## Важные грабли

- Первую сцену всегда начинать с 0: в v10 отрезались первые 3–6 секунд из-за привязки к первой содержательной сцене.
- Не резать мастер-аудио по сценам и не добавлять паузы повторно: так раньше накапливался рассинхрон.
- Границы переводить в **абсолютные номера кадров**, затем вычитать соседние. Не округлять длительность каждой сцены независимо.
- В concat задавать `duration = frames / fps`. B-frames и хвостовые padding timestamps приводили к дрейфу. Новый рендер использует `-bf 0` для всех фрагментов.
- Относительные пути в concat интерпретируются относительно самого списка. Внутри рендера использовать абсолютные пути.
- Для неподвижных кадров достаточно 2–3 fps. Текущий профиль: 1920×1080, 3 fps, H.264/yuv420p, CRF 24, veryfast, AAC 128k, faststart.
- Субтитры **не вшивать**: SRT → `mov_text`, язык `rus`. Удалять теги исполнения и U+0301 из отображаемого текста. Длинные реплики дробить и переносить строки. Внутри реплик время фраз оценено по длине текста, это **не forced alignment**.
- Старые квитанции имеют разные JSON fingerprint: обычные 87 реплик — словарь/UTF-8; 6 реплик Деннетта — словарь/ASCII escaping; 4 Чалмерса — список `[voice_id, payload]`/UTF-8. Пробелы сериализации тоже значимы. Не объявлять исправный кэш потерянным и не пересинтезировать автоматически.

## «Зомби»: исходные артефакты вне Git

В рабочем пространстве:
- `art/zombi-elevenlabs/audio-v3/`: 97 MP3/квитанций в `segments/`, `source-script.json`, `cast.json`, `timeline.json`, мастер `zombies-elevenlabs-v3.mp3`.
- Мастер: 558.733061 с; SHA-256 `8c51731385cff298ffdad40e8ec647da8af07253da536586300ce52e66257db5`.
- Сценарий в Git: SHA-256 `391fc52e7c4e51e74a84c7947d12267010c86648d3c07a6bfc9fb7d3afbe2f8c`.
- `art/zombi-elevenlabs/illustrations-v1/scenes.json`: 9 сцен; начала реплик **1,11,20,28,46,57,76,81,93**. Картинки уже в Git, `books/zombies/images/`.
- `art/zombi-elevenlabs/video-v1/`: content-addressed `utterance-cache/` и переносимый `render-job/`.

Не брать каст v2: там Чалмерс и Деннетт ещё стоковые голоса. В v3 оба заменены на пародийные клоны. Исходный мастер для первого фильма не пересобирать: это сохранит ровно ту озвучку, которую слушал пользователь. MP3/кэши не входят в этот репозиторий — одной копии Git недостаточно для восстановления аудио.

## Облачная машина

`juno-ruaccent`, Yandex Cloud, instance `fhmnqpoj3ncgner71pdv`, зона ru-central1-a. Проверка 30 ноября: STOPPED, **2 CPU / 16 GiB**, диск сохранён. Исторические сведения про 8 CPU и старый IP не считать текущими.

- Старт/стоп через Compute API после разрешения. Получить новый публичный IP через GET: он меняется. Не запускать старый `scratch/yc_up.py`: он дополнительно увеличивает число CPU.
- Локальный `prep/homographs/yc_iam.py` печатает IAM token: вызывать только с захватом stdout, не импортировать и не выводить токен в логи.
- SSH через `.ssh/config_yc` (ubuntu, промежуточный Frankfurt-хост). Проверить место на диске; старые книги не удалять автоматически.
- На VM раньше сохранялись `~/vid/`, `~/v11work`, ffmpeg и окружения. Проверять live, не полагаться на память.
- Для рендера передать только автономный `elevenlabs_video.py` и `render-job/`: секреты ElevenLabs не нужны. `python3 elevenlabs_video.py render --job /absolute/render-job --output /absolute/result.mp4`.
- Доставлять крупный результат через приватный S3 объект и временную подписанную ссылку. Не публиковать YouTube/VK без отдельного запроса. Старые S3 credentials хранились на VM в `~/vid/yandex_s3_static`; в Git — только описание пути, не значения.

## Приёмка

Запустить тесты. Проверить 97 входных реплик, 9 картинок, хеши, первый кадр с нуля, число/длительности потоков ffprobe. Полностью декодировать финальный MP4 через ffmpeg. Извлечь SRT и сравнить текст с исходным. Проверить переключение сцен и отсутствие вшитых титров на выборочных кадрах. Повторный рендер должен переиспользовать сценовый кэш. Отдельно указать, что автоматическая проверка не заменяет просмотр/прослушивание человеком.

Перед push: явно stage только файлы задачи, проверить staged diff и секреты. Не включать чужие правки `eternal-flame-roles/roles-ch01.md` и `arrows-of-time-roles/roles-ch01.md`.

## V2 scene overrides and restored project mark (2026-11-30)

- Updated scripts use 96 stable-ID segments (translator paragraph 002 removed), 21 changed utterances and 75 reusable clips. Do not feed revised text to the original-v3-only `prepare` command. Use cache-first synthesis followed by `assemble`.
- `assemble --scene-map books/zombies/video-inputs/scenes.json` explicitly replaces the base job's scene list using project image files; otherwise the base job deliberately preserves its old scenes. V2 has 16 anchors: 1,4,5,6,7,8,9,11,20,24,28,46,57,76,81,93.
- The historical mark was found on the rendering VM in `/home/ubuntu/vid/link_overlay.sh`; `/home/ubuntu/vid/link.txt` contains `https://github.com/anatolix/narrator/`. That pipeline stamped source JPGs. The portable pipeline now stamps rendered frames instead: `render --watermark`, with the same font/opacity/outline/offsets. Original images and photographic sources remain untouched.
- For portraits set `render.image_fit` to `contain` in the portable job. The alternative/default `cover` may crop faces. `render.narrator_watermark=true` records the mark in the job itself. Both choices affect the actual filter and therefore the fragment cache key.
- Keep video V1 and its audio v3 unchanged; deliver new video V2 and audio v4 into a separate Yandex Disk folder. Never commit API keys, upload URLs or presigned delivery URLs.
