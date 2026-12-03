#!/usr/bin/env python3
import os,sys,json,time,shutil,hashlib,subprocess
from pathlib import Path
import requests
W=Path.cwd();repo=W/'narrator';project=repo/'books/fine-structure-elevenlabs-v12EL';job=W/'art/fine-structure-elevenlabs/v12EL/ch41';folder=Path(__file__).resolve().parent;out=job/'acronym-expansion'
sys.path.insert(0,str(repo/'src'));import elevenlabs_chapter_audio as a;import elevenlabs_sequential as seq
load=seq.load;save=seq.save;sha=seq.sha
def gate():
 s=load(job.parent/'queue-state.json');assert s['stage']=='WAITING_ASR_REVIEW' and s['pending_reviews']==[40,41]
 for n in [40,41]:assert not (job.parent/f'ch{n}'/'review.json').exists() and not (job.parent/f'ch{n}'/'pending-request.json').exists()
def setup():
 gate();out.mkdir(exist_ok=True);spec=load(folder/'repair-plan.json');assert spec['chunks']==[87]
 q=object.__new__(seq.Queue);q.w=W;q.repo=repo;q.project=project;q.runner=repo/'src/elevenlabs_chapter_audio.py';q.env={**os.environ,'GIT_SSH_COMMAND':f'ssh -i {W}/.ssh/id_ed25519 -o IdentitiesOnly=yes -o ConnectTimeout=20'}
 head=q.git('rev-parse','HEAD');assert q.git('ls-remote','origin','refs/heads/main').split()[0]==head
 for name in ['repair.py','repair-plan.json','plan.json','human.md','source-script.json']:
  f=folder/name;assert hashlib.sha256(q.cmd(['git','-C',repo,'show',head+':'+str(f.relative_to(repo))])).hexdigest()==sha(f)
 for name,h in spec['old_file_sha256'].items():assert sha(job/name)==h
 for name,h in spec['new_file_sha256'].items():assert sha(folder/name)==h
 assert load(job/'audio-receipt.json')['sha256']==spec['source_master_sha256']
 assert sha(job/'cache'/spec['old_audio_name'])==spec['source_chunk_sha256']
 a.ROOT=job;a.PLAN=load(job/'plan.json');a.EXPECTED_CHAPTER=41;a.guard();assert all(a.valid(c) for c in a.PLAN['chunks'])
 assert load(job/'prepush-proof.json')['runner_sha256']==sha(q.runner)
 np=load(folder/'plan.json');c=np['chunks'][86];assert spec['payload']['text']==c['text'] and spec['payload']['voice_id']==c['voice_id']
 for k in ['model_id','voice_settings','language_code','output_format']:assert spec['payload'][k]==np[k]==a.PLAN[k]
 return spec,head,q

def synthesize():
 spec,head,q=setup();marker=out/'synthesis-started.json';assert not marker.exists() and not (out/'87-receipt.json').exists(),'No blind TTS retry'
 quota=q.quota();assert quota['remaining']>len(spec['payload']['text'])+1000
 save(marker,{'commit':head,'payload':spec['payload'],'quota':quota,'time':time.time()})
 p=spec['payload'];r=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+p['voice_id'],params={'output_format':p['output_format']},json={k:v for k,v in p.items() if k not in ['voice_id','output_format']},headers={'xi-api-key':(W/'.secrets/elevenlabs_api_key').read_text().strip()},timeout=(30,180),allow_redirects=False)
 assert r.status_code==200,('TTS HTTP',r.status_code)
 assert 'audio' in r.headers.get('Content-Type','') and len(r.content)>1000
 f=out/'87.mp3';f.write_bytes(r.content);save(out/'87-receipt.json',{'sha256':sha(f),'bytes':f.stat().st_size,'payload':p,'request_id':r.headers.get('request-id'),'character_cost':r.headers.get('character-cost'),'commit':head})
 subprocess.run(['ffmpeg','-v','error','-i',str(f),'-f','null','-'],check=True)
 print('CANDIDATE READY; verify separately before apply',flush=True)

def apply():
 spec,head,q=setup();assert not (out/'apply-started.json').exists(),'No blind apply retry'
 candidate=out/'87.mp3';r=load(out/'87-receipt.json');v=load(out/'87-review.json');assert v['approved'] and sha(candidate)==r['sha256']==v['audio_sha256']
 assert v['heard_text']==spec['expected_normalized_text']
 # Review must also be published before touching the master.
 for name in ['87-review.json','87-receipt.json','87-verification-scribe.json','87-verification-yandex.json']:
  f=folder/name;assert sha(f)==sha(out/name);assert hashlib.sha256(q.cmd(['git','-C',repo,'show',head+':'+str(f.relative_to(repo))])).hexdigest()==sha(f)
 backup=out/'before';backup.mkdir(exist_ok=False)
 for p in job.iterdir():
  if p.is_file():shutil.copy2(p,backup/p.name)
 save(out/'apply-started.json',{'commit':head,'spec':spec,'time':time.time()})
 # Publish canonical revised inputs; old source_fragment and span remain historical provenance.
 paths=[]
 for name in ['plan.json','source-script.json','human.md']:
  dest=folder.parent/name;shutil.copy2(folder/name,dest);paths.append(dest)
 for name,dest in [('source-script.json',project/'chapters/script-ch41.json'),('human.md',project/'chapters/ch41/human.md')]:
  shutil.copy2(folder/name,dest);paths.append(dest)
 commit=q.publish(paths,'Apply authorized expansion of both chapter41 calendar abbreviations to source')
 for name in ['plan.json','source-script.json','human.md']:shutil.copy2(folder/name,job/name)
 a.PLAN=load(job/'plan.json');a.guard();c=a.PLAN['chunks'][86];payload,f,receipt=a.entry(c);assert payload==spec['payload'] and not f.exists() and not receipt.exists()
 duration=float(json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(candidate)]))['format']['duration'])
 shutil.copy2(candidate,f);save(receipt,{'payload':payload,'sha256':sha(f),'bytes':f.stat().st_size,'duration':duration,'request_id':r['request_id'],'character_cost':r['character_cost'],'created':time.time(),'repair':{'method':'user_authorized_acronym_expansion_wholeclip','source_chunk_sha256':spec['source_chunk_sha256'],'authorization':spec['authorization']}})
 assert all(a.valid(c) for c in a.PLAN['chunks'])
 save(job/'prepush-proof.json',{'chapter':41,'commit':commit,'remote_verified':True,'plan_sha256':sha(job/'plan.json'),'runner_sha256':sha(q.runner),'files':{str(p.relative_to(repo)):sha(p) for p in paths},'verified_at':time.time(),'prior_proof':'acronym-expansion/before/prepush-proof.json','candidate_synthesis_commit':r['commit']})
 q.assemble(job,41)
 before=load(backup/'timeline.json');after=load(job/'timeline.json');assert len(before)==len(after)==166 and [b['id'] for b,c in zip(before,after) if b['audio_sha256']!=c['audio_sha256']]==[87]
 save(out/'asr-started.json',{'audio_sha256':load(job/'audio-receipt.json')['sha256'],'time':time.time()})
 with (out/'transcribe.log').open('wb') as log:
  p=subprocess.run([sys.executable,'-u',str(q.runner),'transcribe','--job',str(job),'--chapter','41'],input=(W/'.secrets/elevenlabs_api_key').read_bytes(),stdout=log,stderr=subprocess.STDOUT,env=q.env)
 assert p.returncode==0,'No blind ASR retry'
 save(job/'transcript-audio.json',{'sha256':load(job/'audio-receipt.json')['sha256']});q.compare(job)
 save(out/'repair-receipt.json',{'chapter':41,'changed_chunks':[87],'unchanged_from_previous':165,'source_master_sha256':spec['source_master_sha256'],'new_master_sha256':load(job/'audio-receipt.json')['sha256'],'new_source_sha256':sha(job/'source-script.json'),'commit':commit,'review':'REQUIRED','full_human_listening':False})
 print('EXPANSION APPLIED; full ASR diff review required; no approvals written',flush=True)
if __name__=='__main__':
 assert len(sys.argv)==2 and sys.argv[1] in ['synthesize','apply'];{'synthesize':synthesize,'apply':apply}[sys.argv[1]]()
