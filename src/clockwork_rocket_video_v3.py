#!/usr/bin/env python3
"""Build Clockwork Rocket v3EL chapter videos on the YC VM and import them to Disk."""
from __future__ import annotations
import argparse, json, re, shutil, subprocess, sys, tarfile, time
from pathlib import Path
import boto3, requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path('/home/deepseek/deepseek/work')
REPO = ROOT / 'narrator'
AUDIO = ROOT / 'art/clockwork-rocket-elevenlabs/v3EL'
SCENES = REPO / 'books/clockwork-rocket-scenes'
STAGE = ROOT / 'cr-video/staging'
OUT = ROOT / 'cr-video/out'
CONFIG = '/home/deepseek/.ssh/config_yc'
DISK_FOLDER = 'disk:/Juno/clockwork rocket V3EL'
S3_BUCKET = 'juno-ruaccent-2027131566'
S3_PREFIX = 'cr-video/v3EL'
TOKEN = Path('/home/deepseek/deepseek/.secrets/yandex-oauth-token').read_text().strip()
S3_RAW = Path('/home/deepseek/deepseek/.secrets/yandex_s3_static').read_text().split()
s3 = boto3.client('s3', endpoint_url='https://storage.yandexcloud.net', region_name='ru-central1',
                  aws_access_key_id=S3_RAW[0], aws_secret_access_key=S3_RAW[-1])
DURATION = json.loads((REPO / 'books/clockwork-rocket-elevenlabs-v3EL/production.json').read_text())
TITLES = {21: 'Послесловие', 22: 'Приложения', 23: 'О романе', 24: 'Интервью'}


def norm(s):
    s = s.lower().replace('ё', 'е')
    s = re.sub(r'[^а-яa-z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def parse_scenes():
    text = (SCENES / 'scenes.md').read_text(encoding='utf-8')
    chapters, cur = {}, None
    for line in text.splitlines():
        m = re.match(r'^## Глава (\d+)', line)
        if m:
            cur = int(m.group(1)); chapters[cur] = []; continue
        if cur is None:
            continue
        m = re.match(r'^- \*\*(\d+)\.\*\*(.*)$', line)
        if not m:
            continue
        q = re.search(r'«([^»]+)»\s*→\s*«([^»]+)»', m.group(2))
        chapters[cur].append({'num': int(m.group(1)), 'start_quote': q.group(1) if q else None})
    return chapters


def parse_srt(path):
    cues = []
    for block in re.split(r'\n\s*\n', Path(path).read_text(encoding='utf-8').strip()):
        lines = block.splitlines()
        if len(lines) < 2 or '-->' not in lines[1]:
            continue
        a, _ = lines[1].split('-->')
        def ts(x):
            h, m, rest = x.strip().split(':'); s, ms = rest.split(',')
            return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
        cues.append({'start': ts(a), 'text': ' '.join(lines[2:])})
    return cues


def scene_starts(ch, duration):
    scenes = parse_scenes().get(ch, [])
    if not scenes:
        return None
    cues = parse_srt(AUDIO / f'ch{ch:02}' / f'clockwork-rocket-v3EL-ch{ch:02}.srt')
    starts, prev = [], -1
    for i, sc in enumerate(scenes):
        if i == 0:
            starts.append(0.0); continue
        q = norm(sc['start_quote'] or '')
        found = None
        if q:
            for j in range(prev + 1, len(cues)):
                if q in norm(cues[j]['text']):
                    found = j; break
            if found is None:
                best, ratio = None, 0
                for j in range(prev + 1, len(cues)):
                    r = __import__('difflib').SequenceMatcher(None, q, norm(cues[j]['text'])).ratio()
                    if r > ratio:
                        ratio, best = r, j
                if ratio >= 0.55:
                    found = best
        if found is None:
            starts.append(None)
        else:
            t = cues[found]['start']
            if starts and starts[-1] is not None and t <= starts[-1]:
                t = starts[-1] + 1.0
            starts.append(t); prev = found
    for i, v in enumerate(starts):
        if v is None:
            left = next((starts[j] for j in range(i - 1, -1, -1) if starts[j] is not None), 0.0)
            right = next((starts[j] for j in range(i + 1, len(starts)) if starts[j] is not None), None)
            starts[i] = left + ((right - left) / 2 if right else 180.0)
    for i in range(1, len(starts)):
        if starts[i] <= starts[i - 1]:
            starts[i] = starts[i - 1] + 1.0
    return starts


def title_card(ch):
    img = Image.new('RGB', (1920, 1080), (13, 20, 28))
    draw = ImageDraw.Draw(img)
    for y in range(1080):
        k = int(13 + 18 * y / 1080)
        draw.line([(0, y), (1920, y)], fill=(k, k + 6, k + 14))
    bold = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    reg = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    f1 = ImageFont.truetype(bold, 78)
    f2 = ImageFont.truetype(reg, 46)
    f3 = ImageFont.truetype(reg, 34)
    def center(text, font, y, fill):
        w = draw.textlength(text, font=font)
        draw.text(((1920 - w) / 2, y), text, font=font, fill=fill)
    center('ЗАВОДНАЯ РАКЕТА', f1, 380, (235, 238, 242))
    center(f'часть {ch:02} · {TITLES[ch]}', f2, 520, (180, 200, 220))
    center('Грег Иган', f3, 650, (150, 165, 180))
    return img


def prepare(ch):
    prod = DURATION[f'chapter_{ch:02}']
    duration = float(prod['duration_seconds'])
    stage = STAGE / f'ch{ch:02}'
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    shutil.copyfile(AUDIO / f'ch{ch:02}' / f'clockwork-rocket-v3EL-ch{ch:02}.mp3', stage / 'audio.mp3')
    shutil.copyfile(AUDIO / f'ch{ch:02}' / f'clockwork-rocket-v3EL-ch{ch:02}.srt', stage / 'subs.srt')
    scenes = parse_scenes().get(ch, [])
    starts = scene_starts(ch, duration)
    lines = []
    if scenes and starts:
        for i, sc in enumerate(scenes):
            src = SCENES / 'scenes-img' / f'ch{ch:02}-s{sc["num"]:02}.png'
            if not src.is_file():
                raise RuntimeError(f'missing image {src}')
            shutil.copyfile(src, stage / src.name)
            end = starts[i + 1] if i + 1 < len(starts) else duration
            lines.append(f"file '{src.name}'")
            lines.append(f'duration {max(end - starts[i], 0.1) + (10.0 if i == len(scenes) - 1 else 0.0):.6f}')
            if i == len(scenes) - 1:
                lines.append(f"file '{src.name}'")
    else:
        img = title_card(ch)
        img.save(stage / f'ch{ch:02}-title.png')
        lines.append(f"file 'ch{ch:02}-title.png'")
        lines.append(f'duration {duration + 10.0:.6f}')
        lines.append(f"file 'ch{ch:02}-title.png'")
    (stage / 'concat.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (stage / 'meta.json').write_text(json.dumps({'chapter': ch, 'duration': duration,
                                                 'scenes': len(scenes) or 1}, ensure_ascii=False))
    return stage, duration


def ssh(cmd, data=None, timeout=120):
    return subprocess.run(['ssh', '-F', CONFIG, 'yc', cmd], input=data,
                          capture_output=True, text=True, timeout=timeout)


def scp(src, dst, timeout=600):
    return subprocess.run(['scp', '-F', CONFIG, str(src), f'yc:{dst}'],
                          capture_output=True, text=True, timeout=timeout)


def transfer(stage, ch):
    tar = Path(f'/tmp/cr-ch{ch:02}.tgz')
    with tarfile.open(tar, 'w') as tf:
        for p in stage.iterdir():
            tf.add(p, arcname=p.name)
    remote = f'/home/ubuntu/cr-video/ch{ch:02}'
    r = ssh(f'mkdir -p {remote}')
    if r.returncode:
        raise RuntimeError(r.stderr)
    r = scp(tar, f'/home/ubuntu/cr-video/ch{ch:02}.tgz')
    if r.returncode:
        raise RuntimeError(r.stderr)
    r = ssh(f'cd {remote} && tar xf ~/cr-video/ch{ch:02}.tgz && rm -f ~/cr-video/ch{ch:02}.tgz')
    if r.returncode:
        raise RuntimeError(r.stderr)
    tar.unlink(missing_ok=True)
    return remote


def render(remote, duration):
    cmd = (f'cd {remote} && setsid nohup bash ~/cr-video/render.sh {remote} {duration} '
           f'</dev/null > render.log 2>&1 & echo OK')
    try:
        r = subprocess.run(['ssh', '-F', CONFIG, 'yc', cmd],
                           capture_output=True, text=True, timeout=15)
        if r.returncode:
            raise RuntimeError(r.stderr)
    except subprocess.TimeoutExpired:
        pass  # the detached render keeps running on the VM
    deadline = time.time() + 1800
    while time.time() < deadline:
        time.sleep(10)
        q = ssh(f'pgrep -f "[r]ender.sh {remote}" >/dev/null && echo RUN || echo DONE')
        if 'DONE' in q.stdout:
            probe = ssh(f'ffprobe -v error -show_entries format=duration,size -of json {remote}/out.mp4')
            if probe.returncode == 0 and probe.stdout.strip():
                data = json.loads(probe.stdout)['format']
                got = float(data['duration'])
                if abs(got - duration) > 3.0:
                    raise RuntimeError(f'duration mismatch {got} vs {duration}')
                return int(data['size'])
    raise RuntimeError(f'render timeout {remote}')


def s3_put_url(ch):
    return s3.generate_presigned_url('put_object',
        Params={'Bucket': S3_BUCKET, 'Key': f'{S3_PREFIX}/ch{ch:02}.mp4'}, ExpiresIn=7200)


def s3_get_url(ch):
    return s3.generate_presigned_url('get_object',
        Params={'Bucket': S3_BUCKET, 'Key': f'{S3_PREFIX}/ch{ch:02}.mp4'}, ExpiresIn=7200)


def upload_s3(remote, ch):
    url = s3_put_url(ch)
    r = ssh(f'read url; curl -sS -X PUT -T {remote}/out.mp4 "$url" -o /tmp/put.out -w "%{{http_code}}"',
            data=url + '\n', timeout=600)
    if r.returncode or r.stdout.strip() != '200':
        raise RuntimeError(f'S3 PUT failed: {r.stdout} {r.stderr}')
    s3.head_object(Bucket=S3_BUCKET, Key=f'{S3_PREFIX}/ch{ch:02}.mp4')


def ensure_disk_folder():
    r = requests.put('https://cloud-api.yandex.net/v1/disk/resources',
                     params={'path': DISK_FOLDER},
                     headers={'Authorization': 'OAuth ' + TOKEN}, timeout=60)
    if r.status_code not in (201, 409):
        raise RuntimeError(f'Disk mkdir HTTP {r.status_code}: {r.text[:300]}')


def disk_import(ch):
    url = s3_get_url(ch)
    path = f'{DISK_FOLDER}/clockwork-rocket-v3EL-ch{ch:02}.mp4'
    r = requests.post('https://cloud-api.yandex.net/v1/disk/resources/upload',
                      params={'path': path, 'url': url, 'overwrite': 'true'},
                      headers={'Authorization': 'OAuth ' + TOKEN}, timeout=90)
    if r.status_code not in (200, 202):
        raise RuntimeError(f'Disk import HTTP {r.status_code}: {r.text[:300]}')
    payload = r.json()
    op = payload.get('operation_id') or payload.get('href', '').rstrip('/').split('/')[-1]
    if not op:
        return
    deadline = time.time() + 900
    while time.time() < deadline:
        time.sleep(5)
        q = requests.get(f'https://cloud-api.yandex.net/v1/disk/operations/{op}',
                         headers={'Authorization': 'OAuth ' + TOKEN}, timeout=60).json()
        if q.get('status') == 'success':
            return
        if q.get('status') == 'failed':
            raise RuntimeError(f'Disk import failed: {q}')
    raise RuntimeError('Disk import timeout')


def disk_stat(ch):
    path = f'{DISK_FOLDER}/clockwork-rocket-v3EL-ch{ch:02}.mp4'
    for attempt in range(36):
        r = requests.get('https://cloud-api.yandex.net/v1/disk/resources',
                         params={'path': path, 'fields': 'size,md5'}, headers={'Authorization': 'OAuth ' + TOKEN},
                         timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code != 404:
            raise RuntimeError(f'Disk stat HTTP {r.status_code}')
        time.sleep(5)
    raise RuntimeError('Disk stat 404 after retries')


def cleanup(ch):
    ssh(f'rm -rf /home/ubuntu/cr-video/ch{ch:02}')
    try:
        s3.delete_object(Bucket=S3_BUCKET, Key=f'{S3_PREFIX}/ch{ch:02}.mp4')
    except Exception:
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--from', dest='start', type=int, default=1)
    p.add_argument('--to', dest='end', type=int, default=24)
    p.add_argument('--plan-only', action='store_true')
    a = p.parse_args()
    STAGE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    ensure_disk_folder()
    for ch in range(a.start, a.end + 1):
        print(f'=== chapter {ch:02} prepare ===', flush=True)
        stage, duration = prepare(ch)
        print(f'prepared {ch:02}: {duration:.1f}s, files {len(list(stage.iterdir()))}', flush=True)
        if a.plan_only:
            continue
        remote = transfer(stage, ch)
        print(f'transferred {ch:02}', flush=True)
        size = render(remote, duration)
        print(f'rendered {ch:02}: {size} bytes', flush=True)
        upload_s3(remote, ch)
        print(f's3 uploaded {ch:02}', flush=True)
        disk_import(ch)
        st = disk_stat(ch)
        if int(st['size']) != size:
            raise RuntimeError(f'Disk size mismatch {st["size"]} != {size}')
        print(f'disk import {ch:02}: {st["size"]} bytes', flush=True)
        cleanup(ch)
        print(f'CHAPTER {ch:02} DONE', flush=True)
    print('ALL DONE', flush=True)


if __name__ == '__main__':
    main()
