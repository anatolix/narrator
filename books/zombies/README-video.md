# Zombies — ElevenLabs slideshow video

**Current V2.1:** [build/QC receipt](video-build-v21.json), 549.667 s, 24,097,383 bytes. Removed the first duplicated word from clips 10 and 48 (0.80 s and 0.85 s respectively); zero new TTS calls. Original V2 and cache preserved. Final-video snippets ASR-checked as «Итак, начинаем» and «Да». 16 scenes, GitHub mark and switchable subtitles retained. [Video, MP3 and SRT](https://disk.yandex.ru/client/disk/Juno/zombies%20V2.1). Current timeline: `video-inputs/timeline-v21.json`; repaired cache: `art/zombi-elevenlabs/video-v21/cache`. Use the V2.1 render job as the future assembly base.

**Previous V2:** [build/QC receipt](video-build-v2.json), 551.334 s (9:11), 1920×1080, 16 frames/scenes, 182 switchable Russian captions, 24,146,326 bytes. Audio v4 contains the revised 96-segment script: 21 new TTS calls + 75 cached clips. All 16 frames, subtitle text, full decode and audio/master alignment passed; human listening review is pending. GitHub URL watermark restored, portraits fitted without cropping. [Video, MP3 and SRT on Yandex Disk](https://disk.yandex.ru/client/disk/Juno/zombies%20V2); V1 remains unchanged. Current timeline is `video-inputs/timeline-v2.json`; `timeline.json` remains the historical V1 timeline.

[Architecture, historical pitfalls and cloud runbook](../../docs/elevenlabs-video-pipeline.md).

Historical V1, built on 2026-11-30 on `juno-ruaccent`: [verified build receipt](video-build-v1.json), 558.69 s, 1920×1080, 9 scenes, 183 switchable Russian captions, 23,719,127 bytes. Existing audio reused; zero synthesis requests. Voice cast, utterance timeline and scene anchors are preserved in `video-inputs/`; media/cache remain outside Git. Temporary signed download URLs are deliberately not committed.

Standalone, cache-first pipeline: `narrator/src/elevenlabs_video.py`. It does not alter the existing Yandex/SpeechKit video pipelines. Python standard library plus `ffmpeg`/`ffprobe` are sufficient. The initial v3 build uses the already-mastered audio and its 97-entry proven timeline; it does not call ElevenLabs.

## Historical V1 bootstrap (safe; no API or synthesis)

`prepare`/`import-cache` intentionally validate the frozen 97-segment v3 source, not the revised 96-segment script. Use the explicit historical project below. For current/future versions use `assemble`, not `prepare`.

Run from the workspace root with the main conda Python (or another Python 3):

```sh
PY=/home/vellum/miniconda3/envs/main/bin/python
$PY narrator/src/elevenlabs_video.py import-cache --project narrator/books/zombies/video-project-v1.json
$PY narrator/src/elevenlabs_video.py prepare --project narrator/books/zombies/video-project-v1.json
```

`import-cache` checks current dialogue byte-for-byte against `source-script.json`, validates role/voice assignment and each legacy request fingerprint (including the alternate original-receipt fingerprint used by the parody clips), then imports all 97 MP3s into a content-addressed cache. Keys include exact UTF-8 text (tags and U+0301 stress included), voice ID, model, language, voice settings, and output format. Each imported item gets a new SHA-256 audio checksum receipt; cache hits re-check that checksum. A text, voice, settings, format, or audio change becomes a miss/rejection. No synthesis is attempted by this command.

`prepare` verifies the 97-entry timeline, cast, mastered audio checksum/receipt, duration (558.733061s), nine segment-ID scene anchors and image checksums. It creates `art/zombi-elevenlabs/video-v1/render-job/` containing the mastered audio, nine images, SRT, and portable `job.json`; copy that directory to the rendering VM as needed. Subtitles strip square-bracket audio-direction tags and combining acute stress marks, sentence-split long lines, then split into cues of up to 90 characters and wrap display lines at 45 characters. Their phrase timing is distributed proportionally inside each utterance using the supplied timeline. **This is estimated phrase-level timing, not word-forced alignment.**

## Render (run on the designated rendering VM, not a local workstation)

```sh
$PY narrator/src/elevenlabs_video.py render \
  --job art/zombi-elevenlabs/video-v1/render-job \
  --output zombies-elevenlabs-v3.mp4
```

The default is 1920×1080 H.264/yuv420p at 3 fps, veryfast/CRF 24, AAC 128k, switchable Russian `mov_text` subtitles, and `+faststart`. Set `--fps 2` or `--fps 3` if desired. It renders scene-only reusable MP4 fragments and attaches the supplied continuous mastered audio. Fragment cache keys include schema v1, image SHA-256, exact frame count, and all encoding/filter parameters; checksums are validated before reuse. Absolute scene boundaries are rounded to frame indices first, avoiding cumulative rounding drift; scene 1 always begins at frame 0 and the last boundary is the full audio duration. Old jobs remain unmarked by default. `render --watermark` restores the original bottom-right `https://github.com/anatolix/narrator/` mark (DejaVu Sans, size 26, white 85%, black 60% outline, offsets 24/18). It is a visible URL, not a clickable MP4 overlay. The full drawtext filter is part of the scene cache key, so unmarked fragments cannot be reused accidentally. Job setting `render.narrator_watermark=true` also enables it. `render.image_fit="contain"` fits/pads instead of cropping, preserving authentic portrait photos. Subtitles remain a separate switchable track.

## Optional scene-map override (`--scene-map`)

By default, `assemble` reads scene anchors *only* from `--base-job`'s own `job.json` — new images added later to the project's scene map (`books/zombies/video-inputs/scenes.json`) are otherwise ignored, because `base-job` is a snapshot from an earlier `prepare`/`assemble` run. The published v1 video (9 scenes, `art/zombi-elevenlabs/video-v1/render-job`) is unaffected by this: it is unchanged unless you explicitly opt in below. The 16-scene map (intro 4–9 plus the second NYC anchor at segment 24) lives at `books/zombies/video-inputs/scenes.json` and is what `--scene-map` picks up once a new base job/assemble pass is ready for it.

```sh
$PY narrator/src/elevenlabs_video.py assemble \
  --project narrator/books/zombies/video-project.json \
  --script narrator/books/zombies/script-elevenlabs.json \
  --base-job art/zombi-elevenlabs/video-v1/render-job \
  --job art/zombi-elevenlabs/video-v2/render-job \
  --scene-map narrator/books/zombies/video-inputs/scenes.json
```

`--scene-map` takes the same compact JSON array shape as `video-inputs/scenes.json` (`id`, `start_segment`, `title`, `folder` per entry, optionally `image_sha256`), and uses `ctx["images"]` (the `images:` path from `--project`'s `video-project.json`, i.e. `books/zombies/images/`) as the source of each scene's `{folder}.jpg` — not `--base-job`'s own copied images. Everything is validated *before* any cache lookup or ffmpeg work runs:

- the map must be a non-empty JSON array of objects, each with `id`/`start_segment`/`title`/`folder`;
- scene IDs must be unique;
- every `start_segment` must reference an existing segment ID in `--script`;
- anchors must be strictly increasing in segment order (duplicate or out-of-order anchors are rejected);
- the first scene must anchor at segment 1;
- each referenced image must exist under `ctx["images"]`, and if the entry declares `image_sha256`, it must match the file's actual checksum (silent image swaps are caught the same way `render`'s own fragment cache already catches them).

Omit `--scene-map` and behavior is unchanged: `assemble` uses `--base-job`'s existing scene anchors and copies images from `--base-job` itself, exactly as before this flag existed.

## Explicit future synthesis

Cache-only is the default; tests and `import-cache`, `prepare`, and `render` make no network calls. Only the separate command below can request synthesis, and it requires the explicit opt-in flag:

```sh
$PY narrator/src/elevenlabs_video.py synthesize \
  --script path/to/changed-script.json --allow-synthesis
```

It fills cache misses only (unchanged matching utterances are reused), using `ELEVENLABS_API_KEY` or, if absent, `.secrets/elevenlabs_api_key`. This command makes paid external API requests. After filling explicitly approved cache misses, use `assemble --script changed-script.json --base-job art/zombi-elevenlabs/video-v1/render-job --job art/zombi-elevenlabs/video-v2/render-job`. It never calls the API: missing or corrupt cached clips fail before assembly. It preserves existing `gap_after` by segment ID (0.22 s for new IDs), decodes cached clips, applies the original mastering settings, and recomputes the timeline, subtitles and scene boundaries. Keep stable segment IDs; removed scene anchors require a revised scene map. Run media assembly on the rendering VM. Do not use the initial-build `prepare` against changed text: it deliberately requires the v3 source. Pass `--project narrator/books/zombies/video-project.json` after the subcommand (except standalone `render`) to load project paths and voice settings.

## Tests

```sh
$PY -m unittest discover -s narrator/src/tests -v
```

Tests make no API/network requests and use no credentials. Two assembly tests use tiny local ffmpeg-generated silent clips; input integration tests also read the existing local v3 artifacts. No full video rendering runs in the test suite.

`test_elevenlabs_scene_override.py` is a separate, fully isolated test file for the `--scene-map` override: it validates `load_scene_map()` directly (unique IDs, known segment IDs, strictly increasing anchors, first-anchor-at-segment-1, image existence/checksum) and runs `assemble()` end-to-end both with and without `--scene-map` using tiny synthetic ffmpeg clips under a temp directory — never touching the real script/scene/image files. Historical initial-build tests must use the frozen v3 script/timeline/scene snapshot, not the current revised script. The production guard intentionally refuses to match new text against old mastered audio.

## Re-render the prepared V2 (no synthesis)

```sh
$PY narrator/src/elevenlabs_video.py render \
  --job art/zombi-elevenlabs/video-v2/render-job \
  --output zombies-v2.mp4 --watermark
```

The delivered V2 job has `render.image_fit="contain"` and `render.narrator_watermark=true`. For a future restitch use this V2 job as `--base-job` to retain both settings and gap timings. Keep V1 snapshots unchanged.
