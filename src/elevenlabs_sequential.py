#!/usr/bin/env python3
"""Sequential v12EL production. No parallel chapters; push-before-pay; explicit ASR review gate.
Run in a persistent user service. State/audio/cache live outside Git. No credentials in logs.
"""
import argparse,fcntl,hashlib,itertools,json,os,re,shutil,subprocess,sys,time,traceback,difflib
from pathlib import Path
import requests

def load(p):return json.loads(Path(p).read_text())
def save(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def words(s):return re.findall(r'[а-яa-z0-9]+',s.lower().replace('ё','е').replace('\u0301',''))
class Queue:
 def __init__(self,w,conversation):
  self.w=Path(w).resolve();self.repo=self.w/'narrator';self.project=self.repo/'books/fine-structure-elevenlabs-v12EL';self.root=self.w/'art/fine-structure-elevenlabs/v12EL';self.root.mkdir(parents=True,exist_ok=True);self.state=self.root/'queue-state.json';self.conversation=conversation
  self.runner=self.repo/'src/elevenlabs_chapter_audio.py';self.env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {self.w}/.ssh/id_ed25519 -o IdentitiesOnly=yes -o ConnectTimeout=20'}
  self.cli=shutil.which('assistant');assert self.cli
  self.lock=(self.root/'queue.lock').open('w');fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 def cmd(self,cmd,**kw):return subprocess.check_output(list(map(str,cmd)),env=self.env,stderr=subprocess.STDOUT,**kw)
 def git(self,*args):return self.cmd(['git','-C',self.repo,*args]).decode().strip()
 def status(self,stage,ch=None,**extra):
  save(self.state,{'stage':stage,'chapter':ch,'updated':time.time(),**extra});print(stage,ch,extra,flush=True)
 def wake(self,reason):
  hint='Fine Structure v12EL sequential queue event. Read art/fine-structure-elevenlabs/v12EL/queue-state.json and narrator/books/fine-structure-elevenlabs-v12EL/SEQUENTIAL.md. '+reason+' Follow the runbook; never start another chapter or retry a paid POST independently.'
  try:out=self.cmd([self.cli,'conversations','wake',self.conversation,'--source','fs-v12el-queue','--hint',hint,'--json'],timeout=60);save(self.root/'last-wake.json',{'time':time.time(),'result':out.decode()})
  except Exception as e:print('Wake failed',type(e).__name__,flush=True)
 def warn(self,message,kind):
  self.cmd([self.cli,'notifications','send','--title','Fine Structure — ElevenLabs','--message',message,'--conversation-id',self.conversation,'--channels','vellum','--dedupe-key','fs-v12el-'+kind,'--json'],timeout=90)
 def quota(self):
  key=(self.w/'.secrets/elevenlabs_api_key').read_text().strip()
  last=None
  for attempt in range(5):
   try:
    r=requests.get('https://api.elevenlabs.io/v1/user/subscription',headers={'xi-api-key':key},timeout=45,allow_redirects=False)
    if r.status_code==200:
     d=r.json();return {'character_count':d['character_count'],'character_limit':d['character_limit'],'remaining':d['character_limit']-d['character_count'],'time':time.time()}
    last='Quota HTTP '+str(r.status_code)
    if r.status_code<500:break
   except requests.exceptions.RequestException as e:
    last='Quota request error '+str(e)
   time.sleep(min(30,2**attempt*2))
  raise AssertionError(last or 'Quota check failed with no response')
 def low(self,q,needed=0):return q['remaining']<max(10000,int(.2*q['character_limit'])) or q['remaining']<needed+1000
 def publish(self,paths,message):
  assert not self.git('diff','--cached','--name-only'),'Other staged changes: stop rather than include them'
  self.git('fetch','origin','main');assert self.git('rev-parse','HEAD')==self.git('rev-parse','origin/main'),'Remote diverged'
  self.git('add','--',*[str(p.relative_to(self.repo)) for p in paths]);self.git('diff','--cached','--check')
  if self.git('diff','--cached','--name-only'):self.git('commit','-m',message)
  self.git('push','origin','main');commit=self.git('rev-parse','HEAD');assert self.git('ls-remote','origin','refs/heads/main').split()[0]==commit
  return commit
 def prepare(self,ch):
  folder=self.project/'production'/f'ch{ch:02}';job=self.root/f'ch{ch:02}';folder.mkdir(parents=True,exist_ok=True);job.mkdir(parents=True,exist_ok=True)
  source=self.project/'chapters'/f'ch{ch:02}'/'script.json';human=self.project/'chapters'/f'ch{ch:02}'/'human.md';castpath=self.project/'cast.json';s=load(source);cast=load(castpath);assert s['chapter']==ch
  title=s['segments'][1]['spoken_text'].replace('\u0301','').rstrip('.');title=re.sub(r'[/\\:*?"<>|]','-',title)
  chunks=[]
  for (block,role),rs in itertools.groupby(s['segments'],key=lambda x:(x['source_block'],x['role'])):
   rows=list(rs);assert all(x['gap_after']==0 for x in rows[:-1]);c=cast['roles'][role];assert c['voice_id']
   chunks.append({'id':len(chunks)+1,'source_block':block,'role':role,'segment_ids':[x['id'] for x in rows],'text':' '.join(x['text'] for x in rows),'spoken_text':' '.join(x['spoken_text'] for x in rows),'gap_after':rows[-1]['gap_after'],'voice_id':c['voice_id'],'voice_name':c['voice_name']})
  plan={'version':'v12EL','chapter':ch,'authorized_chapters':[ch],'authorization':getattr(self,'authorization','2026-12-02: continue chapters sequentially; commit/push human.md and synthesis scripts before ElevenLabs; monitor credits'),'title':f'{ch:02} — {title}','output_name':f'{ch:02} - {title}.mp3','source_script_sha256':sha(source),'human_sha256':sha(human),'cast_sha256':sha(castpath),'model_id':s['model_id'],'language_code':'ru','voice_settings':cast['voice_settings'],'output_format':'mp3_44100_128','chunks':chunks,'estimated_text_characters':sum(len(c['text']) for c in chunks),'source_stress_count':sum(c['spoken_text'].count('\u0301') for c in chunks)}
  if (job/'plan.json').exists():assert load(job/'plan.json')==plan,'Existing job plan changed: explicit reconciliation required'
  save(folder/'plan.json',plan)
  for src,name in [(source,'source-script.json'),(human,'human.md'),(castpath,'cast.json')]:shutil.copy2(src,folder/name)
  state=load(self.project/'production.json');state[f'chapter_{ch:02}']={'status':getattr(self,'prepared_status','PREPARED_FOR_SEQUENTIAL_SYNTHESIS'),'plan':f'production/ch{ch:02}/plan.json','human_md':f'chapters/ch{ch:02}/human.md'};save(self.project/'production.json',state)
  paths=[*folder.iterdir(),self.project/'production.json',source,human,castpath,self.runner,self.repo/'src/elevenlabs_sequential.py']
  paths+=getattr(self,'publication_extras',[])
  commit=self.publish(paths,f'Prepare Fine Structure v12EL chapter {ch:02} before ElevenLabs synthesis')
  verify=[source,human,castpath,self.runner,self.repo/'src/elevenlabs_sequential.py',folder/'plan.json',folder/'source-script.json',folder/'human.md',folder/'cast.json']
  verify+=getattr(self,'publication_extras',[])
  blobs={}
  for p in verify:
   rel=str(p.relative_to(self.repo));b=self.cmd(['git','-C',self.repo,'show',commit+':'+rel]);assert hashlib.sha256(b).hexdigest()==sha(p);blobs[rel]=sha(p)
  for name in ['plan.json','source-script.json','human.md','cast.json']:shutil.copy2(folder/name,job/name)
  proof={'chapter':ch,'commit':commit,'remote_verified':True,'plan_sha256':sha(job/'plan.json'),'runner_sha256':sha(self.runner),'files':blobs,'verified_at':time.time()};save(job/'prepush-proof.json',proof)
  self.cmd([sys.executable,self.runner,'check','--job',job,'--chapter',ch]);return job,folder,plan,commit
 def local_stage(self,stage,job,ch):
  args=[sys.executable,'-u',self.runner,stage,'--job',job,'--chapter',ch]
  if stage=='synthesize':args+=['--allow-synthesis']
  key=(self.w/'.secrets/elevenlabs_api_key').read_bytes() if stage in ['synthesize','transcribe'] else b''
  if stage=='transcribe' and (job/'transcript.json').exists() and (job/'transcript-audio.json').exists():
   assert load(job/'transcript-audio.json')['sha256']==load(job/'audio-receipt.json')['sha256'];return
  with (job/(stage+'.log')).open('ab') as log:
   p=subprocess.Popen(list(map(str,args)),stdin=subprocess.PIPE,stdout=log,stderr=subprocess.STDOUT,env=self.env);p.stdin.write(key);p.stdin.close()
   while p.poll() is None:
    live=job/'quota-live.json';flag=self.root/'credit-warning-sent.json'
    if stage=='synthesize' and live.exists() and not flag.exists():
     q=load(live)
     if self.low(q):
      self.warn(f'В ElevenLabs осталось {q["remaining"]:,} кредитов. Завершаю текущую главу {ch}; следующую не начну без достаточного запаса.','low-during-'+str(ch));save(flag,q)
    time.sleep(5)
   assert p.returncode==0,stage+' failed; inspect '+str(job/(stage+'.log'))
  if stage=='transcribe':save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']})
 def ssh(self,command):return self.cmd(['ssh','-F',self.w/'.ssh/config_yc','yc',command],timeout=600)
 def assemble(self,job,ch):
  # Verify current cloud identity/IP before using the configured SSH target.
  token=self.cmd([sys.executable,self.w/'prep/homographs/yc_iam.py']).decode().strip();r=requests.get('https://compute.api.cloud.yandex.net/compute/v1/instances/fhmnqpoj3ncgner71pdv',headers={'Authorization':'Bearer '+token},timeout=40);r.raise_for_status();d=r.json();ip=d['networkInterfaces'][0]['primaryV4Address']['oneToOneNat']['address'];conf=(self.w/'.ssh/config_yc').read_text();assert d['status']=='RUNNING' and ('HostName '+ip) in conf,'Cloud IP/status changed; inspect before SSH'
  remote=f'/home/ubuntu/fine-structure-v12EL-ch{ch:02}'
  self.ssh(f'set -e; mkdir -p {remote}; test $(df -Pk /home/ubuntu | tail -1 | awk \'{{print $4}}\') -gt 650000; touch {remote}/OWNED_BY_SEQUENTIAL')
  shutil.copy2(self.runner,job/'run_audio.py')
  tar=subprocess.Popen(['tar','-C',str(job),'-czf','-','plan.json','source-script.json','human.md','cast.json','run_audio.py','cache'],stdout=subprocess.PIPE)
  p=subprocess.run(['ssh','-F',str(self.w/'.ssh/config_yc'),'yc',f'tar xzf - -C {remote}'],stdin=tar.stdout,stdout=subprocess.PIPE,stderr=subprocess.PIPE);tar.stdout.close();assert tar.wait()==0 and p.returncode==0,'Cloud transfer failed'
  self.ssh(f'/home/ubuntu/venv/bin/python -u {remote}/run_audio.py assemble --job {remote} --chapter {ch}')
  # Known filenames generated by our own process, not remote third-party archives.
  name=load(job/'plan.json')['output_name'];cmd=f'cd {remote} && tar czf - '+__import__('shlex').quote(name)+' timeline.json ffprobe.json audio-receipt.json'
  proc=subprocess.Popen(['ssh','-F',str(self.w/'.ssh/config_yc'),'yc',cmd],stdout=subprocess.PIPE)
  out=subprocess.run(['tar','xzf','-','-C',str(job)],stdin=proc.stdout,stdout=subprocess.PIPE,stderr=subprocess.PIPE);proc.stdout.close();assert proc.wait()==0 and out.returncode==0,'Audio download failed'
  a=load(job/'audio-receipt.json');assert sha(job/a['file'])==a['sha256'];return remote
 def compare(self,job):
  plan=load(job/'plan.json');tr=load(job/'transcript.json');a=words(' '.join(c['spoken_text'] for c in plan['chunks']));b=words(tr['text']);sm=difflib.SequenceMatcher(None,a,b,autojunk=False);diffs=[]
  for op,i,j,k,l in sm.get_opcodes():
   if op!='equal':diffs.append({'op':op,'expected':' '.join(a[i:j]),'heard':' '.join(b[k:l]),'before':' '.join(a[max(0,i-6):i]),'after':' '.join(a[j:j+6]),'expected_range':[i,j],'heard_range':[k,l]})
  save(job/'speech-comparison.json',{'expected_words':len(a),'heard_words':len(b),'ratio':sm.ratio(),'diffs':diffs,'audio_sha256':load(job/'audio-receipt.json')['sha256'],'transcript_sha256':sha(job/'transcript.json')})
 def review(self,job,ch):
  self.status('WAITING_ASR_REVIEW',ch,job=str(job.relative_to(self.w)),differences=len(load(job/'speech-comparison.json')['diffs']))
  review=job/'review.json'
  if not review.exists():self.wake('Chapter finished: review EVERY difference in speech-comparison.json against source and transcript. If acceptable, write review.json with approved:true, audio_sha256 and transcript_sha256 matching the files, and notes explaining every discrepancy. If real missing/repeated speech, write approved:false and report; never rubber-stamp a ratio. Queue waits here and will handle delivery/next chapter itself.')
  while not review.exists():time.sleep(10)
  r=load(review);assert r['approved'] is True,'ASR review rejected; manual repair required';assert r['audio_sha256']==load(job/'audio-receipt.json')['sha256'] and r['transcript_sha256']==sha(job/'transcript.json'),'Stale ASR review'
 def deliver(self,job):
  import boto3
  a=load(job/'audio-receipt.json');audio=job/a['file'];assert sha(audio)==a['sha256'];key='ydisk/fs-v12EL-'+a['sha256'][:20]+'.mp3';bucket='juno-ruaccent-2027131566';raw=(self.w/'.secrets/yandex_s3_static').read_text().split();s3=boto3.client('s3',endpoint_url='https://storage.yandexcloud.net',region_name='ru-central1',aws_access_key_id=raw[0],aws_secret_access_key=raw[-1]);s=requests.Session();s.headers['Authorization']='OAuth '+(self.w/'.secrets/yandex_disk_oauth_token').read_text().strip();api='https://cloud-api.yandex.net/v1/disk/resources';folder='/Juno/fine structure A12EL';path=folder+'/'+a['file']
  r=s.put(api,params={'path':folder},timeout=60);assert r.status_code in (201,409)
  r=s.get(api,params={'path':path},timeout=60)
  if r.status_code==200:assert r.json()['sha256']==a['sha256'],'Refusing to overwrite different audio'
  else:
   assert r.status_code==404;s3.upload_file(str(audio),bucket,key,ExtraArgs={'ContentType':'audio/mpeg'});url=s3.generate_presigned_url('get_object',Params={'Bucket':bucket,'Key':key},ExpiresIn=3600)
   r=s.post(api+'/upload',params={'path':path,'url':url,'overwrite':'false'},timeout=90);assert r.status_code==202;href=r.json()['href']
   for _ in range(150):
    r=s.get(href,timeout=60);assert r.status_code==200;st=r.json()['status']
    if st=='success':break
    assert st!='failed','Disk import failed';time.sleep(3)
   else:raise RuntimeError('Disk timeout')
  r=s.get(api,params={'path':path},timeout=60);assert r.status_code==200;m=r.json();assert (m['size'],m['sha256'])==(a['bytes'],a['sha256']);s3.delete_object(Bucket=bucket,Key=key);save(job/'delivery.json',{'chapter':a['chapter'],'path':path,'size':m['size'],'sha256':m['sha256'],'duration':a['duration'],'verification':'Disk native SHA256 and size match'})
 def run(self):
  prod=load(self.project/'production.json');assert prod['authorized_synthesis_chapters']==list(range(1,43)) and prod['execution_policy']['max_parallel_chapters']==1
  for ch in range(2,43):
   prod=load(self.project/'production.json')
   if prod.get(f'chapter_{ch:02}',{}).get('status')=='DELIVERED':continue
   q=self.quota();raw=load(self.project/'chapters'/f'ch{ch:02}'/'script.json');needed=sum(len(x['text'])+1 for x in raw['segments'])
   if self.low(q,needed):
    self.status('HALTED_CREDITS',ch,quota=q,conservative_next_chapter_characters=needed)
    self.warn(f'Озвучка остановлена перед главой {ch}: осталось {q["remaining"]:,} кредитов ElevenLabs. Для следующей главы консервативная оценка — до {needed:,}; оставляю запас, тариф и оплату не меняю.','credits-'+str(ch));self.wake('Credit guard stopped the queue; report the actual balance and delivered chapters, do not restart or purchase credits.');return
   self.status('PREPARING_AND_PUSHING',ch,quota=q);job,folder,plan,commit=self.prepare(ch)
   self.status('SYNTHESIZING',ch,job=str(job.relative_to(self.w)),commit=commit,chunks=len(plan['chunks']),quota=q);self.local_stage('synthesize',job,ch)
   self.status('ASSEMBLING',ch,job=str(job.relative_to(self.w)));remote=self.assemble(job,ch)
   self.status('TRANSCRIBING',ch,job=str(job.relative_to(self.w)));self.local_stage('transcribe',job,ch);self.compare(job);self.review(job,ch)
   self.status('DELIVERING',ch,job=str(job.relative_to(self.w)));self.deliver(job)
   names=['prepush-proof.json','audio-receipt.json','synthesis-receipt.json','speech-comparison.json','review.json','delivery.json','quota-before.json','quota-after.json']
   for name in names:shutil.copy2(job/name,folder/name)
   prod=load(self.project/'production.json');prod[f'chapter_{ch:02}'].update(status='DELIVERED',pre_synthesis_commit=commit,delivery=load(job/'delivery.json'),human_listening_approved=False);save(self.project/'production.json',prod)
   self.publish([*[folder/n for n in names],self.project/'production.json'],f'Record verified Fine Structure v12EL chapter {ch:02} audio delivery')
   # Delete only this queue's generated cloud scratch, after local+Disk checksums passed.
   self.ssh(f'test -f {remote}/OWNED_BY_SEQUENTIAL && rm -rf -- {remote}')
   self.status('CHAPTER_DELIVERED',ch,delivery=load(job/'delivery.json'),quota=self.quota())
  self.status('COMPLETE',42);self.wake('All authorized chapters delivered. Summarize completion and remaining credits.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--conversation',required=True);a=p.parse_args();q=Queue(a.workspace,a.conversation)
 try:q.run()
 except Exception as e:
  old=load(q.state) if q.state.exists() else {};q.status('HALTED_ERROR',old.get('chapter'),previous_stage=old.get('stage'),error=str(e)[:800]);traceback.print_exc();q.wake('Queue halted on an error. Inspect state and logs. Preserve all caches. Do not retry paid calls or skip quality review blindly.');sys.exit(1)
