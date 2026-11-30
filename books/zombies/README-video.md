# Zombies — ElevenLabs slideshow video

[Architecture, historical pitfalls and cloud runbook](../../docs/elevenlabs-video-pipeline.md).

Built on 2026-11-30 on `juno-ruaccent`: [verified build receipt](video-build-v1.json), 558.69 s, 1920×1080, 9 scenes, 183 switchable Russian captions, 23,719,127 bytes. Existing audio reused; zero synthesis requests. Voice cast, utterance timeline and scene anchors are preserved in `video-inputs/`; media/cache remain outside Git. Temporary signed download URLs are deliberately not committed.

Standalone, cache-first pipeline: `narrator/src/elevenlabs_video.py`. It does not alter the existing Yandex/SpeechKit video pipelines. Python standard library plus `ffmpeg`/`ffprobe` are sufficient. The initial v3 build uses the already-mastered audio and its 97-entry proven timeline; it does not call ElevenLabs.

## Initial build (safe; no API or synthesis)

Run from the workspace root with the main conda Python (or another Python 3):

```sh
PY=/home/vellum/miniconda3/envs/main/bin/python
$PY narrator/src/elevenlabs_video.py import-cache
$PY narrator/src/elevenlabs_video.py prepare
```

`import-cache` checks current dialogue byte-for-byte against `source-script.json`, validates role/voice assignment and each legacy request fingerprint (including the alternate original-receipt fingerprint used by the parody clips), then imports all 97 MP3s into a content-addressed cache. Keys include exact UTF-8 text (tags and U+0301 stress included), voice ID, model, language, voice settings, and output format. Each imported item gets a new SHA-256 audio checksum receipt; cache hits re-check that checksum. A text, voice, settings, format, or audio change becomes a miss/rejection. No synthesis is attempted by this command.

`prepare` verifies the 97-entry timeline, cast, mastered audio checksum/receipt, duration (558.733061s), nine segment-ID scene anchors and image checksums. It creates `art/zombi-elevenlabs/video-v1/render-job/` containing the mastered audio, nine images, SRT, and portable `job.json`; copy that directory to the rendering VM as needed. Subtitles strip square-bracket audio-direction tags and combining acute stress marks, sentence-split long lines, then split into cues of up to 90 characters and wrap display lines at 45 characters. Their phrase timing is distributed proportionally inside each utterance using the supplied timeline. **This is estimated phrase-level timing, not word-forced alignment.**

## Render (run on the designated rendering VM, not a local workstation)

```sh
$PY narrator/src/elevenlabs_video.py render \
  --job art/zombi-elevenlabs/video-v1/render-job \
  --output zombies-elevenlabs-v3.mp4
```

The default is 1920×1080 H.264/yuv420p at 3 fps, veryfast/CRF 24, AAC 128k, switchable Russian `mov_text` subtitles, and `+faststart`. Set `--fps 2` or `--fps 3` if desired. It renders scene-only reusable MP4 fragments and attaches the supplied continuous mastered audio. Fragment cache keys include schema v1, image SHA-256, exact frame count, and all encoding/filter parameters; checksums are validated before reuse. Absolute scene boundaries are rounded to frame indices first, avoiding cumulative rounding drift; scene 1 always begins at frame 0 and the last boundary is the full audio duration. No titles, logos or watermarks are added.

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
