"""Archive only a confirmed terminal failed import under the video queue lock."""
import fcntl, hashlib, json, subprocess, time
from pathlib import Path
import requests
W=Path.cwd();root=W/'art/fine-structure-elevenlabs/video-v12EL';p=root/'ch25'
lock=(root/'queue.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
assert subprocess.check_output(['systemctl','--user','show','fs-v12el-video.service','-p','MainPID','--value'],text=True).strip()=='0'
marker=p/'delivery.pending.json';old=p/'delivery.failed-import-1.json';assert not old.exists()
op=json.loads(marker.read_text());q=json.loads((p/'qc.json').read_text());h=hashlib.sha256((p/'output.mp4').read_bytes()).hexdigest()
assert op['method']=='s3_import' and op['sha256']==h==q['sha256'] and q['full_decode']=='PASS'
assert op['bytes']==(p/'output.mp4').stat().st_size
s=requests.Session();s.headers['Authorization']='OAuth '+(W/'.secrets/yandex_disk_oauth_token').read_text().strip()
r=s.get(op['href'],timeout=60);assert r.status_code==200 and r.json()['status']=='failed'
m=s.get('https://cloud-api.yandex.net/v1/disk/resources',params={'path':op['path']},timeout=60);assert m.status_code==404
receipt={'checked':time.time(),'operation_status':r.json(),'destination_http':404,'old_mainpid':0,'pending_sha256':hashlib.sha256(marker.read_bytes()).hexdigest(),'video_sha256':h,'bytes':op['bytes'],'action':'archive terminal failed marker; permit normal non-overwriting delivery retry; preserve render cache'}
(p/'import-recovery-receipt.json').write_text(json.dumps(receipt,indent=2));marker.rename(old)
print(json.dumps(receipt))
