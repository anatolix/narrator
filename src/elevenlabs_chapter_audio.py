#!/usr/bin/env python3
import argparse,hashlib,json,sys,time,subprocess,wave
from pathlib import Path
import requests
ROOT=None
PLAN=None
EXPECTED_CHAPTER=None
def write(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(cmd):return subprocess.check_output(cmd,stderr=subprocess.STDOUT)
def guard():
 assert EXPECTED_CHAPTER in range(1,43) and PLAN['chapter']==EXPECTED_CHAPTER and PLAN['authorized_chapters']==[EXPECTED_CHAPTER], 'Only the explicitly selected chapter is authorized'
 assert sha(ROOT/'cast.json')==PLAN['cast_sha256']
 assert sha(ROOT/'human.md')==PLAN['human_sha256']
 cast=json.loads((ROOT/'cast.json').read_text())
 s=json.loads((ROOT/'source-script.json').read_text());assert s['chapter']==EXPECTED_CHAPTER
 assert sha(ROOT/'source-script.json')==PLAN['source_script_sha256']
 flat=[x for c in PLAN['chunks'] for x in c['segment_ids']];assert flat==[s['id'] for s in s['segments']]
 for c in PLAN['chunks']:
  assert c['voice_id']==cast['roles'][c['role']]['voice_id'], 'Voice differs from published cast'
  rows=[r for r in s['segments'] if r['id'] in c['segment_ids']]
  assert all(r['role']==c['role'] and r['source_block']==c['source_block'] for r in rows)
  assert c['text']==' '.join(r['text'] for r in rows)
  assert c['spoken_text']==' '.join(r['spoken_text'] for r in rows)
  assert c['gap_after']==rows[-1]['gap_after'] and all(r['gap_after']==0 for r in rows[:-1])
 return s
def payload(c):return {'text':c['text'],'voice_id':c['voice_id'],'model_id':PLAN['model_id'],'language_code':PLAN['language_code'],'voice_settings':PLAN['voice_settings'],'output_format':PLAN['output_format']}
def entry(c):
 p=payload(c);k=hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode()).hexdigest();return p,ROOT/'cache'/f'{k}.mp3',ROOT/'cache'/f'{k}.json'
def is_silent_separator(c):
 # Frozen scripts explicitly use [] for a nonspoken editorial separator.
 return c['spoken_text'].strip()=='[]'
def valid(c):
 p,a,r=entry(c)
 return a.exists() and r.exists() and json.loads(r.read_text())['payload']==p and json.loads(r.read_text())['sha256']==sha(a)
def render_silent_separator(c):
 assert is_silent_separator(c), 'Never silence lexical content'
 p,a,r=entry(c);a.parent.mkdir(exist_ok=True)
 # The cache is independently decodable, but assembly uses ONLY the scripted gap.
 # No provider request, spoken words or extra silence are invented.
 run(['ffmpeg','-v','error','-y','-f','lavfi','-i','anullsrc=r=44100:cl=mono','-t','0.5','-c:a','libmp3lame','-b:a','128k',str(a)])
 write(r,{'payload':p,'sha256':sha(a),'bytes':a.stat().st_size,'duration':0.5,
  'request_id':None,'character_cost':'0','created':time.time(),'local_silence':True,
  'assembly_audio_frames':0,'scripted_gap_seconds':c['gap_after'],
  'note':'Nonspoken [] separator; local silent placeholder, not a provider response; assembly retains only gap_after'})
def chunk_pcm(c):
 _,audio,receipt=entry(c)
 if is_silent_separator(c):
  assert json.loads(receipt.read_text()).get('local_silence') is True, 'Separator must have explicit local provenance'
  return b''
 assert not json.loads(receipt.read_text()).get('local_silence'), 'Never discard lexical audio'
 return run(['ffmpeg','-v','error','-i',str(audio),'-f','s16le','-ac','1','-ar','44100','-'])
def subscription_quota(session):
 # Read-only GET only. Never wrap TTS/ASR POST in a retry adapter.
 for attempt in range(5):
  try:
   response=session.get('https://api.elevenlabs.io/v1/user/subscription',timeout=40,allow_redirects=False)
  except (requests.exceptions.Timeout,requests.exceptions.ConnectionError) as exc:
   reason=type(exc).__name__
  else:
   if response.status_code==200:return response.json()
   reason='HTTP '+str(response.status_code)
   if not 500<=response.status_code<600:
    raise RuntimeError('Quota GET failed: '+reason)
  if attempt==4:raise RuntimeError('Quota GET exhausted 5 attempts: '+reason)
  delay=2**(attempt+1)
  print('Read-only quota GET retry',attempt+1,'in',delay,'seconds:',reason,flush=True)
  time.sleep(delay)
def synthesize(allow):
 assert allow,'--allow-synthesis required';guard();proof=json.loads((ROOT/'prepush-proof.json').read_text());assert proof['chapter']==EXPECTED_CHAPTER and proof['remote_verified'] is True;assert proof['plan_sha256']==sha(ROOT/'plan.json') and proof['runner_sha256']==sha(__file__), 'Committed inputs drifted';key=sys.stdin.read().strip();assert key
 ses=requests.Session();ses.headers['xi-api-key']=key
 q=subscription_quota(ses);remaining=q['character_limit']-q['character_count']
 missing=[c for c in PLAN['chunks'] if not valid(c)];assert sum(len(c['text']) for c in missing)+1000<=remaining,'Insufficient credits'
 write(ROOT/'quota-before.json',{k:q[k] for k in ['tier','character_count','character_limit']})
 receipt={'chapter':EXPECTED_CHAPTER,'status':'running','new_requests':[],'reused_chunks':[c['id'] for c in PLAN['chunks'] if valid(c)],'started':time.time()};write(ROOT/'synthesis-receipt.json',receipt)
 pending=ROOT/'pending-request.json'
 if pending.exists():
  previous=json.loads(pending.read_text());old=next(c for c in PLAN['chunks'] if c['id']==previous['chunk'])
  assert valid(old),'UNCERTAIN_PAID_REQUEST: inspect ElevenLabs history before retrying'
  pending.unlink()
 for idx,c in enumerate(missing):
  if is_silent_separator(c):
   render_silent_separator(c);receipt.setdefault('local_silent_separators',[]).append(c['id']);write(ROOT/'synthesis-receipt.json',receipt)
   print('Local silent separator',c['id'],'gap',c['gap_after'],flush=True);continue
  if idx%10==0:
   q=subscription_quota(ses);remaining=q['character_limit']-q['character_count']
   write(ROOT/'quota-live.json',{'character_count':q['character_count'],'character_limit':q['character_limit'],'remaining':remaining,'time':time.time(),'next_chunk':c['id']})
   assert remaining>=len(c['text'])+1000,'CREDIT_STOP: insufficient reserve for next chunk'
  p,a,m=entry(c);a.parent.mkdir(exist_ok=True)
  body={k:v for k,v in p.items() if k not in ['voice_id','output_format']}
  # Never automatically retry a paid POST: a timeout may have consumed credits.
  write(pending,{'chunk':c['id'],'started':time.time(),'payload_sha256':hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
  r=ses.post('https://api.elevenlabs.io/v1/text-to-speech/'+c['voice_id'],params={'output_format':PLAN['output_format']},json=body,timeout=(30,240))
  if r.status_code!=200:raise RuntimeError('TTS failed chunk '+str(c['id'])+' HTTP '+str(r.status_code)+' '+r.text[:500])
  assert len(r.content)>1000 and 'audio' in r.headers.get('Content-Type',''), 'Not audio'
  tmp=a.with_suffix('.tmp.mp3');tmp.write_bytes(r.content)
  info=json.loads(run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(tmp)]));duration=float(info['format']['duration']);assert duration>0.1
  tmp.replace(a);write(m,{'payload':p,'sha256':sha(a),'bytes':a.stat().st_size,'duration':duration,'request_id':r.headers.get('request-id'),'character_cost':r.headers.get('character-cost'),'created':time.time()})
  pending.unlink()
  receipt['new_requests'].append(c['id']);write(ROOT/'synthesis-receipt.json',receipt);print('Synthesized',c['id'],c['segment_ids'][0],c['segment_ids'][-1],round(duration,2),flush=True)
 assert all(valid(c) for c in PLAN['chunks'])
 receipt.update(status='complete',finished=time.time(),all_chunks=len(PLAN['chunks']));write(ROOT/'synthesis-receipt.json',receipt)
 q=subscription_quota(ses);write(ROOT/'quota-after.json',{k:q[k] for k in ['tier','character_count','character_limit']})
 print('SYNTHESIS COMPLETE',flush=True)
def assemble():
 guard();assert all(valid(c) for c in PLAN['chunks']);rate=44100;timeline=[];frames=0
 wav=ROOT/'joined.wav'
 with wave.open(str(wav),'wb') as out:
  out.setnchannels(1);out.setsampwidth(2);out.setframerate(rate)
  for c in PLAN['chunks']:
   _,a,_=entry(c);pcm=chunk_pcm(c);count=len(pcm)//2;gap=round(rate*c['gap_after'])
   timeline.append({**c,'start':frames/rate,'duration':count/rate,'gap_frames':gap,'audio_sha256':sha(a)});out.writeframes(pcm);out.writeframes(b'\0\0'*gap);frames+=count+gap
 output=ROOT/PLAN['output_name']
 run(['ffmpeg','-v','error','-y','-i',str(wav),'-af','loudnorm=I=-16:TP=-1.5:LRA=11','-ar','44100','-ac','1','-c:a','libmp3lame','-b:a','192k','-metadata','title='+PLAN['title'],'-metadata','artist=Сэм Хьюз (qntm)','-metadata','album=Тонкая структура — v12EL',str(output)])
 run(['ffmpeg','-v','error','-i',str(output),'-f','null','-'])
 info=json.loads(run(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(output)]));dur=float(info['format']['duration']);assert abs(dur-frames/rate)<.1
 write(ROOT/'timeline.json',timeline);write(ROOT/'ffprobe.json',info)
 receipt={'chapter':EXPECTED_CHAPTER,'status':'technical_qc_pass','file':output.name,'sha256':sha(output),'bytes':output.stat().st_size,'duration':dur,'pcm_duration':frames/rate,'chunks':len(timeline),'phrases':sum(len(c['segment_ids']) for c in timeline),'source_script_sha256':PLAN['source_script_sha256'],'source_stress_count':PLAN['source_stress_count'],'decode':'PASS','coverage':'all source phrases in source order, no additions/omissions','speech_content_qc':'pending','full_human_listening':False}
 write(ROOT/'audio-receipt.json',receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)
 wav.unlink()
def transcribe():
 guard();key=sys.stdin.read().strip();assert key;r0=json.loads((ROOT/'audio-receipt.json').read_text());p=ROOT/r0['file'];assert sha(p)==r0['sha256']
 with p.open('rb') as f:r=requests.post('https://api.elevenlabs.io/v1/speech-to-text',headers={'xi-api-key':key},data={'model_id':'scribe_v2','language_code':'rus','tag_audio_events':'false','timestamps_granularity':'word','diarize':'false'},files={'file':(p.name,f,'audio/mpeg')},timeout=(30,300))
 if r.status_code!=200:raise RuntimeError('ASR HTTP '+str(r.status_code)+' '+r.text[:500])
 write(ROOT/'transcript.json',r.json());print('TRANSCRIBED',len(r.json().get('words',[])),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('stage',choices=['check','synthesize','assemble','transcribe']);p.add_argument('--job',type=Path,required=True);p.add_argument('--chapter',type=int,required=True);p.add_argument('--allow-synthesis',action='store_true');a=p.parse_args()
 ROOT=a.job.resolve();PLAN=json.loads((ROOT/'plan.json').read_text());EXPECTED_CHAPTER=a.chapter
 if a.stage=='check':guard();print('PLAN VERIFIED:',EXPECTED_CHAPTER,len(PLAN['chunks']),'chunks')
 elif a.stage=='synthesize':synthesize(a.allow_synthesis)
 elif a.stage=='assemble':assemble()
 elif a.stage=='transcribe':transcribe()
