#!/usr/bin/env python3
"""One-off guarded ch37 QA repair. Existing sequential queue MUST remain at its review gate.
No second Queue is started. Targeted repair only; preserve all other cache entries.
Original audio/cache/ASR receipts retained; one duplicate word removed by cloud ffmpeg.
ASR evidence is not full human listening; original source text is unchanged.
"""
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
W=Path.cwd();repo=W/'narrator';job=W/'art/fine-structure-elevenlabs/v12EL/ch37';folder=Path(__file__).resolve().parent
sys.path.insert(0,str(repo/'src'))
import elevenlabs_chapter_audio as a
import elevenlabs_sequential as seq

def load(p):return json.loads(Path(p).read_text())
def save(p,d):a.write(p,d)
def cmd(args,**kw):return subprocess.check_output(list(map(str,args)),stderr=subprocess.STDOUT,**kw)
def gate():
 s=load(job.parent/'queue-state.json');assert s['stage']=='WAITING_ASR_REVIEW' and 37 in s.get('pending_reviews',[])
 assert not (job/'review.json').exists(), 'Do not repair already-approved audio'

def main():
 gate();spec=load(folder/'repair-plan.json');assert spec['chapter']==37
 assert spec['resynthesize_chunks']==[46]
 assert spec['trim_start_seconds']=={}
 assert not (job/'repair-started.json').exists(),'No blind rerun; inspect journal/cache first'
 a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=37;a.guard()
 env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes'}
 head=cmd(['git','-C',repo,'rev-parse','HEAD']).decode().strip()
 assert cmd(['git','-C',repo,'ls-remote','origin','refs/heads/main'],env=env).decode().split()[0]==head
 for p in [folder/'repair.py',folder/'repair-plan.json',folder/'human.md',folder/'source-script.json',repo/'src/elevenlabs_chapter_audio.py']:
  blob=cmd(['git','-C',repo,'show',head+':'+str(p.relative_to(repo))]);assert hashlib.sha256(blob).hexdigest()==a.sha(p)
 proof=load(job/'prepush-proof.json');assert proof['runner_sha256']==a.sha(repo/'src/elevenlabs_chapter_audio.py')
 backup=job/'before-repair';backup.mkdir(exist_ok=False)
 for p in job.iterdir():
  if p.is_file():shutil.copy2(p,backup/p.name)
 (backup/'cache').mkdir()
 for n in [3, 46]:
  c=a.PLAN['chunks'][n-1];assert c['id']==n and a.valid(c)
  _,audio,receipt=a.entry(c)
  for p in [audio,receipt]:shutil.copy2(p,backup/'cache'/p.name)
 save(job/'repair-started.json',{'commit':head,'started':time.time(),'plan':spec})
 proof.update(commit=head,repair_plan_sha256=a.sha(folder/'repair-plan.json'),repair_script_sha256=a.sha(folder/'repair.py'));save(job/'prepush-proof.json',proof)
 # Resynthesize only the backed-up defective chunk, with exact original payload.
 assert not (job/'pending-request.json').exists()
 for n in spec['resynthesize_chunks']:
  _,audio,receipt=a.entry(a.PLAN['chunks'][n-1]);assert a.sha(audio)==a.sha(backup/'cache'/audio.name);audio.unlink();receipt.unlink()
 with (job/'repair-synthesize.log').open('wb') as log:
  p=subprocess.run([sys.executable,'-u',repo/'src/elevenlabs_chapter_audio.py','synthesize','--job',job,'--chapter','37','--allow-synthesis'],input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=env)
 assert p.returncode==0,'Repair synthesis failed; no automatic retry'
 assert load(job/'synthesis-receipt.json')['new_requests']==spec['resynthesize_chunks']
 # Reuse only the cloud/compare utility methods, never run/prepare or a second chapter.
 q=object.__new__(seq.Queue);q.w=W;q.repo=repo;q.runner=repo/'src/elevenlabs_chapter_audio.py';q.env=env
 remote='/home/ubuntu/fine-structure-v12EL-ch37'
 repairs=[]
 for sid,cut in spec['remove_interval_seconds'].items():
  gate();n=int(sid);_,audio,receipt=a.entry(a.PLAN['chunks'][n-1]);old=load(receipt)
  assert a.sha(audio)==a.sha(backup/'cache'/audio.name)
  # The cloud already holds the initial cache; require exact hash before trimming.
  original=f'{remote}/cache/{audio.name}';fixed=f'{remote}/repair-{n}.mp3'
  shell=f'test "$(sha256sum {original} | cut -d" " -f1)" = {old["sha256"]} && ffmpeg -v error -y -i {original} -filter_complex "[0:a]atrim=end=10.65,asetpts=PTS-STARTPTS,afade=t=out:st=10.64:d=0.01[a];[0:a]atrim=start=11.72,asetpts=PTS-STARTPTS,afade=t=in:d=0.01[b];[a][b]concat=n=2:v=0:a=1[out]" -map "[out]" -c:a libmp3lame -b:a 128k {fixed}'
  q.ssh(shell);audio.write_bytes(q.ssh(f'cat {fixed}'))
  info=json.loads(cmd(['ffprobe','-v','error','-show_entries','format=duration','-of','json',audio]))
  old.update(sha256=a.sha(audio),bytes=audio.stat().st_size,duration=float(info['format']['duration']),repair={'method':'trim_duplicate_word','removed_interval_seconds':cut,'original_sha256':a.sha(backup/'cache'/audio.name),'new_tts_calls':0});save(receipt,old);repairs.append({'chunk':n,**old['repair'],'sha256':old['sha256']})
 gate();q.assemble(job,37)
 before={x['id']:x['audio_sha256'] for x in load(backup/'timeline.json')};after={x['id']:x['audio_sha256'] for x in load(job/'timeline.json')};assert [n for n in before if before[n]!=after[n]]==[3, 46], 'Unexpected cache changes'
 # Existing whole-file transcript now refers to original audio, preserved in before-repair.
 save(job/'repair-asr-started.json',{'audio_sha256':load(job/'audio-receipt.json')['sha256'],'started':time.time()})
 with (job/'repair-transcribe.log').open('wb') as log:
  p=subprocess.run([sys.executable,'-u',q.runner,'transcribe','--job',job,'--chapter','37'],input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=env)
 assert p.returncode==0,'Repair ASR failed; inspect before retry'
 save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']});q.compare(job)
 save(job/'repair-receipt.json',{'chapter':37,'commit':head,'resynthesized_chunks':spec['resynthesize_chunks'],'trimmed_chunks':repairs,'other_chunks_unchanged':84,'original_audio_sha256':load(backup/'audio-receipt.json')['sha256'],'repaired_audio_sha256':load(job/'audio-receipt.json')['sha256'],'review':'REQUIRED','full_human_listening':False})
 # Retain original quota-before for the complete chapter spend accounting.
 shutil.copy2(backup/'quota-before.json',job/'quota-before.json')
 initial=load(backup/'synthesis-receipt.json');initial['repair_new_requests']=spec['resynthesize_chunks'];initial['repair_commit']=head;save(job/'synthesis-receipt.json',initial)
 print('REPAIR COMPLETE; queue remains at review gate',flush=True)
if __name__=='__main__':main()
