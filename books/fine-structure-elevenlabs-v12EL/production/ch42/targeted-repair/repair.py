#!/usr/bin/env python3
"""One-shot neutral candidates, independently reviewed before whole-clip replacement."""
import sys,os,json,hashlib,shutil,subprocess,time
from pathlib import Path
import requests
W=Path.cwd();repo=W/'narrator';job=W/'art/fine-structure-elevenlabs/v12EL/ch42';folder=Path(__file__).resolve().parent;out=job/'targeted-repair'
sys.path.insert(0,str(repo/'src'))
import elevenlabs_chapter_audio as a
import elevenlabs_sequential as seq
load=seq.load;save=seq.save;sha=seq.sha

def gate():
 s=load(job.parent/'queue-state.json');assert s['stage']=='WAITING_ASR_REVIEW' and 42 in s['pending_reviews']
 assert not (job/'pending-request.json').exists()
 assert not any((job.parent/f'ch{n}'/'review.json').exists() for n in (42,))

def setup():
 gate();out.mkdir(exist_ok=True);a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=42;a.guard()
 spec=load(folder/'repair-plan.json');assert spec['chapter']==42 and spec['chunks']==[52, 86, 101, 133, 262, 274, 281, 306, 315, 357, 391, 412, 422, 452, 453, 550, 629, 635, 646, 700]
 env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes'}
 def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],env=env)
 head=git('rev-parse','HEAD').decode().strip();assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
 for p in [folder/'repair.py',folder/'repair-plan.json',folder/'human.md',repo/'src/elevenlabs_chapter_audio.py',repo/'src/elevenlabs_sequential.py',folder.parent/'human.md',folder.parent/'source-script.json']:
  assert hashlib.sha256(git('show',head+':'+str(p.relative_to(repo)))).hexdigest()==sha(p)
 assert load(job/'prepush-proof.json')['runner_sha256']==sha(repo/'src/elevenlabs_chapter_audio.py')
 for n in spec['neutral_chunks']:
  c=a.PLAN['chunks'][n-1];p=spec['payloads'][str(n)];assert c['spoken_text']==p['text'] and c['voice_id']==p['voice_id']
  for k in ['model_id','voice_settings','language_code','output_format']:assert p[k]==a.PLAN[k]
 q=object.__new__(seq.Queue);q.w=W;q.repo=repo;q.runner=repo/'src/elevenlabs_chapter_audio.py';q.env=env
 return spec,head,q

def synthesize():
 spec,head,q=setup();assert not (out/'synthesis-started.json').exists(),'No blind rerun'
 assert load(job/'audio-receipt.json')['sha256']==spec['source_master_sha256']
 quota=q.quota();assert quota['remaining']>sum(len(p['text']) for p in spec['payloads'].values())+1000
 save(out/'synthesis-started.json',{'commit':head,'quota':quota,'time':time.time()})
 for n in spec['neutral_chunks']:
  p=spec['payloads'][str(n)];_,f,_=a.entry(a.PLAN['chunks'][n-1]);assert sha(f)==spec['source_chunk_sha256'][str(n)]
  save(out/f'{n}-request-started.json',{'payload':p,'commit':head,'time':time.time()})
  r=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+p['voice_id'],params={'output_format':p['output_format']},json={k:v for k,v in p.items() if k not in ['voice_id','output_format']},headers={'xi-api-key':(W/'.secrets/elevenlabs_api_key').read_text().strip()},timeout=(30,180),allow_redirects=False)
  assert r.status_code==200,('TTS HTTP',r.status_code)
  assert 'audio' in r.headers.get('Content-Type','') and len(r.content)>1000
  f=out/f'{n}.mp3';f.write_bytes(r.content);subprocess.run(['ffmpeg','-v','error','-i',str(f),'-f','null','-'],check=True)
  save(out/f'{n}-receipt.json',{'sha256':sha(f),'bytes':f.stat().st_size,'payload':p,'request_id':r.headers.get('request-id'),'character_cost':r.headers.get('character-cost'),'commit':head})
 # Trim in cloud only. Keep the second utterance, cutting safely inside its preceding silence.
 for sid,cut in spec['trim_start_seconds'].items():
  n=int(sid);_,original,_=a.entry(a.PLAN['chunks'][n-1]);assert sha(original)==spec['source_chunk_sha256'][sid]
  remote='/home/ubuntu/fine-structure-v12EL-ch42';source=f'{remote}/cache/{original.name}';dest=f'{remote}/trim-candidate-{n}.mp3'
  q.ssh(f'test "$(sha256sum {source} | cut -d" " -f1)" = {spec["source_chunk_sha256"][sid]} && ffmpeg -v error -y -i {source} -af atrim=start={cut},asetpts=PTS-STARTPTS,afade=t=in:d=0.01 -c:a libmp3lame -b:a 128k {dest}')
  f=out/f'{n}.mp3';f.write_bytes(q.ssh(f'cat {dest}'))
  save(out/f'{n}-receipt.json',{'sha256':sha(f),'bytes':f.stat().st_size,'request_id':None,'new_tts_calls':0,'trim_start_seconds':cut,'source_chunk_sha256':spec['source_chunk_sha256'][sid],'commit':head})
 print('CANDIDATES READY; independent verification required',flush=True)

def validate_candidate(n, spec, review, receipt, actual_sha, approval):
 # Bind the independently reviewed decision to immutable evidence, not invented ASR text.
 assert review['approved'] is True
 assert actual_sha == receipt['sha256'] == review['audio_sha256'] == approval['audio_sha256']
 assert approval['expected_text'] == review['expected_text'] == spec['expected_normalized_text'][str(n)]
 assert review['heard_text'] == ' '.join(seq.words(review['scribe_text']))
 assert review['status'] == approval['status']
 assert review['note'] and review['full_human_listening'] is False
 if n in [52,452]:
  assert review['candidate_human_listening'] and review['user_acceptance']['by'] == 'Anatoly'
  assert review['user_acceptance']['text'] == approval['user_text']
 elif n == 101:
  assert review['heard_text'].replace('чена','чэна').replace('чен','чэн') == review['expected_text']
 elif n == 262:
  assert review['heard_text'].replace('1970','тысяча девятьсот семидесятый') == review['expected_text']
 elif n == 274:
  assert review['heard_text'].replace('мооку','муоку') == review['expected_text']
  assert receipt['new_tts_calls'] == 0
 else:
  assert review['heard_text'] == review['expected_text']
 return True

def apply():
 spec,head,q=setup();assert not (out/'apply-started.json').exists(),'No blind rerun'
 assert load(job/'audio-receipt.json')['sha256']==spec['source_master_sha256']
 manifest_path=folder/'apply-approvals.json'; manifest=load(manifest_path)
 blob=subprocess.check_output(['git','-C',str(repo),'show',head+':'+str(manifest_path.relative_to(repo))]); assert hashlib.sha256(blob).hexdigest()==sha(manifest_path)
 assert manifest['source_master_sha256']==spec['source_master_sha256']
 assert sha(job/load(job/'audio-receipt.json')['file'])==spec['source_master_sha256']
 assert sha(job/'source-script.json')==manifest['source_script_sha256']
 assert all(a.valid(c) for c in a.PLAN['chunks'])
 assert set(manifest['candidates'])==set(map(str,spec['chunks']))
 for sid,kept in manifest['accepted_original_clips'].items():
  _,f,_=a.entry(a.PLAN['chunks'][int(sid)-1]); assert sha(f)==kept['audio_sha256']
 for n in spec['chunks']:
  for suffix in ['receipt','review','verification-scribe','verification-yandex']:
   published=folder/f'{n}-{suffix}.json';assert published.exists() and sha(published)==sha(out/f'{n}-{suffix}.json')
   blob=subprocess.check_output(['git','-C',str(repo),'show',head+':'+str(published.relative_to(repo))]);assert hashlib.sha256(blob).hexdigest()==sha(published)
  f=out/f'{n}.mp3';r=load(out/f'{n}-receipt.json');v=load(out/f'{n}-review.json');approval=manifest['candidates'][str(n)]
  assert sha(out/f'{n}-review.json')==approval['review_sha256']
  for suffix in ['receipt','verification-scribe','verification-yandex']:
   assert sha(out/f'{n}-{suffix}.json')==approval['evidence_sha256'][suffix]
  validate_candidate(n,spec,v,r,sha(f),approval)
  _,original,_=a.entry(a.PLAN['chunks'][n-1]);assert sha(original)==spec['source_chunk_sha256'][str(n)]
 for n,m in [(306,315),(412,422)]:assert sha(out/f'{n}.mp3')==sha(out/f'{m}.mp3'),'Shared cache aliases differ'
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
  shutil.copy2(candidate,f);old.update(sha256=sha(f),bytes=f.stat().st_size,duration=duration,request_id=pr['request_id'],repair={'method':'whole_clip_neutral_replacement' if n in spec['neutral_chunks'] else 'trim_duplicate_utterance','actual_payload':pr.get('payload'),'trim_start_seconds':pr.get('trim_start_seconds'),'source_chunk_sha256':spec['source_chunk_sha256'][str(n)]});save(r,old)
 q.assemble(job,42)
 before=load(backup/'timeline.json');after=load(job/'timeline.json');assert [b['id'] for b,c in zip(before,after) if b['audio_sha256']!=c['audio_sha256']]==spec['chunks']
 save(out/'asr-started.json',{'audio_sha256':load(job/'audio-receipt.json')['sha256'],'time':time.time()})
 with (out/'transcribe.log').open('wb') as log:
  p=subprocess.run([sys.executable,'-u',str(q.runner),'transcribe','--job',str(job),'--chapter','42'],input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=q.env)
 assert p.returncode==0,'No blind ASR retry'
 save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']});q.compare(job)
 rec={'chapter':42,'neutral_chunks':spec['neutral_chunks'],'trim_chunks':list(spec['trim_start_seconds']),'unchanged_from_intermediate':682,'source_master_sha256':spec['source_master_sha256'],'new_master_sha256':load(job/'audio-receipt.json')['sha256'],'commit':head,'review':'REQUIRED','full_human_listening':False}
 save(out/'repair-receipt.json',rec);print('REPAIR COMPLETE; full diff review required',flush=True)

if __name__=='__main__':
 assert len(sys.argv)==2 and sys.argv[1] in ['synthesize','apply']
 {'synthesize':synthesize,'apply':apply}[sys.argv[1]]()
