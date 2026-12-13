#!/usr/bin/env python3
import json, pathlib, time, sys
import boto3, requests
from boto3.s3.transfer import TransferConfig
from pathlib import Path

ROOT = Path('/home/deepseek/deepseek/work/art/fine-structure-elevenlabs/v13EL')
DISK = 'disk:/Juno/fine structure A13EL'
TOKEN = Path('/home/deepseek/deepseek/.secrets/yandex-oauth-token').read_text().strip()
RAW = Path('/home/deepseek/deepseek/.secrets/yandex_s3_static').read_text().split()
BUCKET = 'juno-ruaccent-2027131566'
PREFIX = 'fine-structure-a13el'
s3 = boto3.client('s3', endpoint_url='https://storage.yandexcloud.net', region_name='ru-central1',
                  aws_access_key_id=RAW[0], aws_secret_access_key=RAW[-1])
CFG = TransferConfig(multipart_threshold=8*1024*1024, multipart_chunksize=16*1024*1024,
                     max_concurrency=4, use_threads=True)


def req(method, **params):
    return requests.request(method, 'https://cloud-api.yandex.net/v1/disk/resources',
                            params=params, headers={'Authorization': 'OAuth '+TOKEN}, timeout=90)


def upload_one(ch):
    job = ROOT / f'ch{ch:02}'
    plan = json.loads((job/'plan.json').read_text())
    local = job / plan['output_name']
    name = local.name
    key = PREFIX + '/' + name
    path = DISK + '/' + name
    d = req('DELETE', path=path, permanently='true')
    if d.status_code not in (204, 404):
        raise RuntimeError('delete '+name+' '+str(d.status_code))
    src_uploaded = False
    for attempt in range(3):
        if not src_uploaded:
            s3.upload_file(str(local), BUCKET, key, ExtraArgs={'ContentType': 'audio/mpeg'}, Config=CFG)
            src_uploaded = True
        url = s3.generate_presigned_url('get_object', Params={'Bucket': BUCKET, 'Key': key}, ExpiresIn=7200)
        r = requests.post('https://cloud-api.yandex.net/v1/disk/resources/upload',
                          params={'path': path, 'url': url, 'overwrite': 'true'},
                          headers={'Authorization': 'OAuth '+TOKEN}, timeout=90)
        if r.status_code not in (200, 202):
            print('import http', name, r.status_code, r.text[:200], flush=True)
            time.sleep(5); continue
        payload = r.json(); op = payload.get('operation_id') or payload.get('href','').rstrip('/').split('/')[-1]
        ok = False
        if op:
            for _ in range(120):
                time.sleep(3)
                q = requests.get('https://cloud-api.yandex.net/v1/disk/operations/'+op,
                                 headers={'Authorization': 'OAuth '+TOKEN}, timeout=60).json()
                if q.get('status') == 'success': ok = True; break
                if q.get('status') == 'failed': break
        if ok:
            for _ in range(24):
                st = req('GET', path=path, fields='size,md5')
                if st.status_code == 200:
                    m = st.json()
                    if int(m['size']) != local.stat().st_size:
                        raise RuntimeError('size mismatch '+name)
                    s3.delete_object(Bucket=BUCKET, Key=key)
                    print('uploaded', ch, name, m['size'], m.get('md5'), flush=True)
                    return
                if st.status_code != 404:
                    raise RuntimeError('stat '+name+' '+str(st.status_code))
                time.sleep(5)
        print('retry', name, 'attempt', attempt+1, flush=True)
        time.sleep(5)
    raise RuntimeError('failed '+name)


def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    ensure = req('PUT', path=DISK)
    if ensure.status_code not in (201, 409):
        raise RuntimeError('mkdir '+str(ensure.status_code))
    for ch in range(start, 43):
        upload_one(ch)
    print('A13EL DONE', flush=True)


if __name__ == '__main__':
    main()
