#!/usr/bin/env python3
"""One-shot neutral candidates, independently reviewed before whole-clip replacement."""
import sys,os,json,hashlib,shutil,subprocess,time
from pathlib import Path
import requests
W=Path.cwd();repo=W/'narrator';job=W/'art/fine-structure-elevenlabs/v12EL/ch37';folder=Path(__file__).resolve().parent;out=job/'neutral-repair'
sys.path.insert(0,str(repo/'src'))
import elevenlabs_chapter_audio as a
import elevenlabs_sequential as seq
load=seq.load;save=seq.save;sha=seq.sha

def gate():
 s=load(job.parent/'queue-state.json');assert s['stage']=='WAITING_ASR_REVIEW' and 37 in s['pending_reviews']
 assert not any((job.parent/f'ch{n}'/'review.json').exists() for n in (36,37))

def setup():
 gate();out.mkdir(exist_ok=True);a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=37;a.guard()
 spec=load(folder/'repair-plan.json');assert spec['chapter']==37 and spec['chunks']==[46,85]
 env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes'}
 def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],env=env)
 head=git('rev-parse','HEAD').decode().strip();assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
 for p in [folder/'repair.py',folder/'repair-plan.json',folder/'human.md',repo/'src/elevenlabs_chapter_audio.py',repo/'src/elevenlabs_sequential.py',folder.parent/'human.md',folder.parent/'source-script.json']:
  assert hashlib.sha256(git('show',head+':'+str(p.relative_to(repo)))).hexdigest()==sha(p)
 assert load(job/'prepush-proof.json')['runner_sha256']==sha(repo/'src/elevenlabs_chapter_audio.py')
 for n in spec['chunks']:
  c=a.PLAN['chunks'][n-1];p=spec['payloads'][str(n)];assert c['spoken_text']==p['text'] and c['voice_id']==p['voice_id']
  for k in ['model_id','voice_settings','language_code','output_format']:assert p[k]==a.PLAN[k]
 q=object.__new__(seq.Queue);q.w=W;q.repo=repo;q.runner=repo/'src/elevenlabs_chapter_audio.py';q.env=env
 return spec,head,q

def synthesize(only85=False):
 spec,head,q=setup(); start=out/('additional85-started.json' if only85 else 'synthesis-started.json');assert not start.exists(),'No blind rerun'
 if only85:assert (out/'46-receipt.json').exists() and not (out/'85-request-started.json').exists() and not (out/'85-receipt.json').exists()
 assert load(job/'repair-receipt.json')['repaired_audio_sha256']==spec['source_master_sha256']
 quota=q.quota();assert quota['remaining']>sum(len(p['text']) for p in spec['payloads'].values())+1000
 save(start,{'commit':head,'quota':quota,'time':time.time()})
 for n in ([85] if only85 else spec['chunks']):
  p=spec['payloads'][str(n)];_,f,_=a.entry(a.PLAN['chunks'][n-1]);assert sha(f)==spec['source_chunk_sha256'][str(n)]
  save(out/f'{n}-request-started.json',{'payload':p,'commit':head,'time':time.time()})
  r=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+p['voice_id'],params={'output_format':p['output_format']},json={k:v for k,v in p.items() if k not in ['voice_id','output_format']},headers={'xi-api-key':(W/'.secrets/elevenlabs_api_key').read_text().strip()},timeout=(30,180),allow_redirects=False)
  assert r.status_code==200,('TTS HTTP',r.status_code)
  assert 'audio' in r.headers.get('Content-Type','') and len(r.content)>1000
  f=out/f'{n}.mp3';f.write_bytes(r.content);subprocess.run(['ffmpeg','-v','error','-i',str(f),'-f','null','-'],check=True)
  save(out/f'{n}-receipt.json',{'sha256':sha(f),'bytes':f.stat().st_size,'payload':p,'request_id':r.headers.get('request-id'),'character_cost':r.headers.get('character-cost'),'commit':head})
 print('CANDIDATES READY; independent verification required',flush=True)

def apply():
 spec,head,q=setup();assert not (out/'apply-started.json').exists(),'No blind rerun'
 assert load(job/'audio-receipt.json')['sha256']==spec['source_master_sha256']
 for n in spec['chunks']:
  f=out/f'{n}.mp3';r=load(out/f'{n}-receipt.json');v=load(out/f'{n}-review.json');assert v['approved'] and sha(f)==r['sha256']==v['audio_sha256'];assert v['heard_text']==spec['expected_normalized_text'][str(n)]
  _,original,_=a.entry(a.PLAN['chunks'][n-1]);assert sha(original)==spec['source_chunk_sha256'][str(n)]
 backup=out/'before';backup.mkdir(exist_ok=False);(backup/'cache').mkdir()
 for p in job.iterdir():
  if p.is_file():shutil.copy2(p,backup/p.name)
 for n in spec['chunks']:
  _,f,r=a.entry(a.PLAN['chunks'][n-1])
  for p in (f,r):shutil.copy2(p,backup/'cache'/p.name)
 save(out/'apply-started.json',{'commit':head,'spec':spec,'time':time.time()})
 for n in spec['chunks']:
  gate();_,f,r=a.entry(a.PLAN['chunks'][n-1]);candidate=out/f'{n}.mp3';pr=load(out/f'{n}-receipt.json');old=load(r)
  duration=float(json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(candidate)]))['format']['duration'])
  shutil.copy2(candidate,f);old.update(sha256=sha(f),bytes=f.stat().st_size,duration=duration,request_id=pr['request_id'],repair={'method':'whole_clip_neutral_replacement','actual_payload':pr['payload'],'source_chunk_sha256':spec['source_chunk_sha256'][str(n)]});save(r,old)
 q.assemble(job,37)
 before=load(backup/'timeline.json');after=load(job/'timeline.json');assert [b['id'] for b,c in zip(before,after) if b['audio_sha256']!=c['audio_sha256']]==[46,85]
 save(out/'asr-started.json',{'audio_sha256':load(job/'audio-receipt.json')['sha256'],'time':time.time()})
 with (out/'transcribe.log').open('wb') as log:
  p=subprocess.run([sys.executable,'-u',str(q.runner),'transcribe','--job',str(job),'--chapter','37'],input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=q.env)
 assert p.returncode==0,'No blind ASR retry'
 save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']});q.compare(job)
 rec={'chapter':37,'neutral_chunks':[46,85],'unchanged_from_intermediate':84,'source_master_sha256':spec['source_master_sha256'],'new_master_sha256':load(job/'audio-receipt.json')['sha256'],'commit':head,'review':'REQUIRED','full_human_listening':False}
 save(out/'repair-receipt.json',rec);print('REPAIR COMPLETE; full diff review required',flush=True)

if __name__=='__main__':
 assert len(sys.argv)==2 and sys.argv[1] in ['synthesize','synthesize85','apply']
 {'synthesize':synthesize,'synthesize85':lambda:synthesize(True),'apply':apply}[sys.argv[1]]()
