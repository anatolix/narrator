"""Single owned cloud renderer + verified non-overwriting Disk delivery; no TTS."""
import fcntl,hashlib,json,os,shlex,shutil,subprocess,sys,time,traceback
from pathlib import Path
import requests
W=Path(__file__).resolve().parents[2];ROOT=W/'art/fine-structure-elevenlabs/video-v12EL';REMOTE='/home/ubuntu/fine-structure-v12EL-video';API='https://cloud-api.yandex.net/v1/disk/resources';FOLDER='/Juno/fine structure V12EL'
def load(p):return json.loads(Path(p).read_text())
def save(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def ssh(command):return subprocess.check_output(['ssh','-F',str(W/'.ssh/config_yc'),'yc',command],stderr=subprocess.STDOUT)
def state(stage,ch=None,**extra):save(ROOT/'state.json',{'stage':stage,'chapter':ch,'updated':time.time(),**extra});print(stage,ch,extra,flush=True)
def get(s,url,**kw):
 for i in range(5):
  try:
   r=s.get(url,timeout=60,**kw)
   if r.status_code<500 and r.status_code!=429:return r
  except (requests.Timeout,requests.ConnectionError):pass
  time.sleep(2**i)
 raise RuntimeError('Read-only GET exhausted')
def deliver(s,path,dest,receipt):
 h=sha(path);size=path.stat().st_size
 def metadata():
  r=get(s,API,params={'path':dest});assert r.status_code in (200,404),f'metadata HTTP{r.status_code}';return r
 r=metadata()
 if r.status_code==200:
  d=r.json();assert (d.get('sha256'),d.get('size'))==(h,size),'Refusing different existing destination'
 else:
  pending=receipt.with_suffix('.pending.json')
  if pending.exists() and load(pending).get('method')!='s3_import':
   recovery=receipt.with_suffix('.recovery.json')
   if not recovery.exists():raise RuntimeError('Unresolved prior upload; inspect before retry')
   a=load(recovery);assert a['approved'] and a['sha256']==h and a['bytes']==size and a['path']==dest and a['old_pending_sha256']==sha(pending)
   assert a['metadata_http_status']==404 and a['old_worker_mainpid']==0
   old=receipt.with_suffix('.direct-put-failed.json');assert not old.exists();pending.replace(old)
  import boto3
  from boto3.s3.transfer import TransferConfig
  raw=(W/'.secrets/yandex_s3_static').read_text().split();bucket='juno-ruaccent-2027131566';key='ydisk/fs-video-v12EL-'+h+path.suffix
  s3=boto3.client('s3',endpoint_url='https://storage.yandexcloud.net',region_name='ru-central1',aws_access_key_id=raw[0],aws_secret_access_key=raw[-1])
  if pending.exists():
   op=load(pending);assert op['sha256']==h and op['path']==dest and op.get('href'),'Unresolved import; inspect before retry'
   href=op['href']
  else:
   s3.upload_file(str(path),bucket,key,ExtraArgs={'Metadata':{'sha256':h}},Config=TransferConfig(max_concurrency=2))
   head=s3.head_object(Bucket=bucket,Key=key);assert head['ContentLength']==size
   # Yandex may omit custom metadata on multipart uploads. Verify actual stored bytes, not metadata.
   body=s3.get_object(Bucket=bucket,Key=key)['Body'];stored=hashlib.sha256()
   try:
    for block in iter(lambda:body.read(1024*1024),b''):stored.update(block)
   finally:body.close()
   assert stored.hexdigest()==h,'S3 stored bytes differ'
   url=s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':key},ExpiresIn=3600)
   op={'path':dest,'sha256':h,'bytes':size,'started':time.time(),'method':'s3_import','s3_key':key}
   save(pending,op)
   r=s.post(API+'/upload',params={'path':dest,'url':url,'overwrite':'false'},timeout=90)
   if r.status_code==409:
    r=metadata();assert r.status_code==200 and (r.json().get('sha256'),r.json().get('size'))==(h,size)
    href=None
   else:
    assert r.status_code==202,f'Import unresolved HTTP{r.status_code}; marker preserved'
    href=r.json()['href'];op['href']=href;save(pending,op)
  if href:
   for _ in range(200):
    r=get(s,href);assert r.status_code==200;status=r.json()['status']
    if status=='success':break
    assert status!='failed','Import failed; preserve marker for inspection'
    time.sleep(3)
   else:raise RuntimeError('Import timed out; preserve operation href')
  r=metadata();assert r.status_code==200
  d=r.json();assert (d.get('sha256'),d.get('size'))==(h,size)
  s3.delete_object(Bucket=bucket,Key=key);pending.unlink()
 save(receipt,{'path':dest,'sha256':h,'bytes':size,'verification':'Disk native SHA256 and size match','completed':time.time()})
def main():
 ROOT.mkdir(parents=True,exist_ok=True);lock=(ROOT/'queue.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 approved=load(ROOT/'approved-inputs.json');assert approved['approved'] and len(approved['chapters'])==42
 for name,h in approved['code'].items():assert sha(W/name)==h,'Changed runner since publication'
 git_env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes'}
 commit=approved['published_commit'];subprocess.run(['git','-C',str(W/'narrator'),'fetch','origin','main'],env=git_env,check=True,stdout=subprocess.DEVNULL)
 subprocess.run(['git','-C',str(W/'narrator'),'merge-base','--is-ancestor',commit,'origin/main'],check=True)
 token=subprocess.check_output([sys.executable,str(W/'prep/homographs/yc_iam.py')],text=True).strip();r=requests.get('https://compute.api.cloud.yandex.net/compute/v1/instances/fhmnqpoj3ncgner71pdv',headers={'Authorization':'Bearer '+token},timeout=40);r.raise_for_status();vm=r.json();ip=vm['networkInterfaces'][0]['primaryV4Address']['oneToOneNat']['address'];assert vm['status']=='RUNNING' and 'HostName '+ip in (W/'.ssh/config_yc').read_text()
 # Marker is created only for a new empty isolated directory, never commandeer an existing one.
 ssh(f'set -e; if test ! -d {REMOTE}; then mkdir {REMOTE}; touch {REMOTE}/OWNED_BY_V12EL_VIDEO; fi; test -f {REMOTE}/OWNED_BY_V12EL_VIDEO')
 s=requests.Session();s.headers['Authorization']='OAuth '+(W/'.secrets/yandex_disk_oauth_token').read_text().strip()
 r=s.put(API,params={'path':FOLDER},timeout=60);assert r.status_code in (201,409)
 for row in approved['chapters']:
  ch=row['chapter'];job=ROOT/f'ch{ch:02}';m=load(job/'manifest.json');assert sha(job/'manifest.json')==row['manifest_sha256'] and m['approved_for_render']
  assert sha(job/'subtitles.srt')==m['subtitle_sha256'] and sha(W/m['audio_source'])==m['audio_sha256']
  if (job/'delivery.json').exists() and (job/'subtitle-delivery.json').exists():
   for rec in ['delivery.json','subtitle-delivery.json']:
    d=load(job/rec);r=get(s,API,params={'path':d['path']});assert r.status_code==200 and (r.json()['sha256'],r.json()['size'])==(d['sha256'],d['bytes'])
   continue
  remote=f'{REMOTE}/ch{ch:02}';state('TRANSFERRING',ch)
  ssh(f'test -f {REMOTE}/OWNED_BY_V12EL_VIDEO && test $(df -Pk /home/ubuntu | tail -1 | awk \'{{print $4}}\') -gt 1000000 && mkdir -p {remote}')
  stage=job/'transfer';stage.mkdir(exist_ok=True)
  for name in ['manifest.json','subtitles.srt']:shutil.copy2(job/name,stage/name)
  shutil.copy2(W/'narrator/src/fine_structure_v12_video_render.py',stage/'render.py')
  if (stage/'audio.mp3').exists():(stage/'audio.mp3').unlink()
  os.link(W/m['audio_source'],stage/'audio.mp3')
  tar=subprocess.Popen(['tar','-C',str(stage),'-cf','-','.'],stdout=subprocess.PIPE)
  transfer=subprocess.run(['ssh','-F',str(W/'.ssh/config_yc'),'yc',f'tar xf - -C {remote}'],stdin=tar.stdout);tar.stdout.close();assert tar.wait()==0 and transfer.returncode==0
  state('RENDERING_AND_QC',ch)
  with (job/'render.log').open('ab') as log:
   subprocess.run(['ssh','-F',str(W/'.ssh/config_yc'),'yc',f'/home/ubuntu/venv/bin/python -u {remote}/render.py {remote}'],stdout=log,stderr=log,check=True)
  state('DOWNLOADING_VERIFIED_VIDEO',ch)
  proc=subprocess.Popen(['ssh','-F',str(W/'.ssh/config_yc'),'yc',f'cd {remote} && tar cf - output.mp4 qc.json'],stdout=subprocess.PIPE)
  p=subprocess.run(['tar','xf','-','-C',str(job)],stdin=proc.stdout);proc.stdout.close();assert proc.wait()==0 and p.returncode==0
  q=load(job/'qc.json');assert q['sha256']==sha(job/'output.mp4') and q['manifest_sha256']==sha(job/'manifest.json') and q['full_decode']=='PASS'
  state('DELIVERING',ch);deliver(s,job/'output.mp4',FOLDER+'/'+m['file'],job/'delivery.json');deliver(s,job/'subtitles.srt',FOLDER+'/'+Path(m['file']).with_suffix('.srt').name,job/'subtitle-delivery.json')
  # Delete only this queue's generated cloud scratch after both native Disk verifications.
  ssh(f'test -f {REMOTE}/OWNED_BY_V12EL_VIDEO && rm -rf -- {remote}')
  shutil.rmtree(stage)
  state('CHAPTER_DELIVERED',ch,delivery=load(job/'delivery.json'))
 state('COMPLETE',42,chapters=42,folder=FOLDER)
if __name__=='__main__':
 try:main()
 except Exception as e:state('HALTED_ERROR',load(ROOT/'state.json').get('chapter') if (ROOT/'state.json').exists() else None,error=type(e).__name__+': '+str(e)[:400]);traceback.print_exc();sys.exit(1)
