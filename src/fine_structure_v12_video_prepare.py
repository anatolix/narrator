"""Deterministic source subtitles and scene anchors against reviewed final v12 audio."""
import bisect,difflib,hashlib,json,re
from pathlib import Path
W=Path(__file__).resolve().parents[2]
ROOT=W/'art/fine-structure-elevenlabs/v12EL'
OUT=W/'art/fine-structure-elevenlabs/video-v12EL'
PROJECT=W/'narrator/books/fine-structure-elevenlabs-v12EL'
def load(p):return json.loads(Path(p).read_text())
def save(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def clean(t):return re.sub(r'\[[^\]]*\]','',t).replace('\u0301','').strip()
def norm(t):return re.findall('[а-яa-z0-9]+',clean(t).lower().replace('ё','е'))
def ts(t):
 m=round(t*1000);return f'{m//3600000:02}:{m//60000%60:02}:{m//1000%60:02},{m%1000:03}'
def aligned(source,tr,duration):
 heard=[];times=[]
 for w in tr['words']:
  if w.get('type')!='word':continue
  ww=norm(w['text'])
  for z,_ in enumerate(ww):times.append((w['start']+(w['end']-w['start'])*z/len(ww),w['start']+(w['end']-w['start'])*(z+1)/len(ww)))
  heard+=ww
 out=[None]*len(source);uncertain=[]
 for op,i,j,k,l in difflib.SequenceMatcher(None,source,heard,autojunk=False).get_opcodes():
  if op=='equal':out[i:j]=times[k:l]
  elif i<j:
   a=times[k][0] if k<l else (times[k-1][1] if k else 0)
   b=times[l-1][1] if k<l else (times[l][0] if l<len(times) else duration)
   b=max(a,b)
   for n in range(i,j):out[n]=(a+(b-a)*(n-i)/(j-i),a+(b-a)*(n-i+1)/(j-i))
   uncertain.append({'source_range':[i,j],'heard_range':[k,l],'source':' '.join(source[i:j]),'heard':' '.join(heard[k:l]),'span_seconds':round(b-a,3)})
 assert all(t is not None for t in out)
 return out,uncertain

def prepare():
 scene_md=(W/'narrator/books/fine-structure-scenes/fine-structure-scenes.md').read_text()
 scenes={}
 for ch,body in re.findall(r'# Глава (\d+)\n(.*?)(?=\n# Глава |\Z)',scene_md,re.S):
  scenes[int(ch)]=[(int(n),anchor.strip()) for n,anchor in re.findall(r'## Сцена (\d+)\n.*?НАЧАЛО: ([^\n]+)',body,re.S)]
 assert len(scenes)==42 and sum(map(len,scenes.values()))==178
 prod=load(PROJECT/'production.json');report=[];manifests=[]
 for ch in range(1,43):
  p=ROOT/f'ch{ch:02}';a=load(p/'audio-receipt.json');tr=load(p/'transcript.json');timeline=load(p/'timeline.json');delivery=load(p/'delivery.json')
  assert prod[f'chapter_{ch:02}']['status']=='DELIVERED'
  assert sha(p/a['file'])==a['sha256']==delivery['sha256']
  assert sha(p/'source-script.json')==a['source_script_sha256']
  if ch==1:assert load(p/'speech-qc.json')['delivery_approved']
  else:
   review=load(p/'review.json');assert review['approved'] and review['audio_sha256']==a['sha256'] and review['transcript_sha256']==sha(p/'transcript.json')
  texts=[clean(c['spoken_text']) for c in timeline];tokens=[w for t in texts for w in norm(t)]
  times,uncertain=aligned(tokens,tr,a['duration'])
  scene_rows=[]
  for num,anchor in scenes[ch]:
   pattern=norm(anchor);matches=[i for i in range(len(tokens)-len(pattern)+1) if tokens[i:i+len(pattern)]==pattern]
   if len(matches)==1:idx=matches[0];method='exact_source'
   else:
    # Report candidate only. Explicit review required before rendering.
    candidates=[]
    for i in range(len(tokens)-len(pattern)+1):
     if not set(tokens[i:i+3]).intersection(pattern[:3]):continue
     score=difflib.SequenceMatcher(None,pattern,tokens[i:i+len(pattern)],autojunk=False).ratio();candidates.append((score,i))
    candidates.sort(reverse=True);score,idx=candidates[0] if candidates else (0,0);method='NEEDS_REVIEW'
    report.append({'chapter':ch,'scene':num,'anchor':anchor,'matches':matches,'candidate_index':idx,'score':score,'candidate':' '.join(tokens[idx:idx+len(pattern)+8])})
   overrides=load(PROJECT/'video-production/reviewed-anchors.json')
   override=overrides.get(f'{ch}:{num}')
   if override:
    idx=override['index'];prefix=norm(override['prefix']);assert tokens[idx:idx+len(prefix)]==prefix
    method='manually_reviewed_source_anchor'
    report=[r for r in report if not (r.get('chapter')==ch and r.get('scene')==num)]
   row={'scene':num,'image':f'ch{ch:02}-s{num:02}.jpg','anchor':anchor,'source_word_index':idx,'anchor_method':method,'anchor_audio_seconds':times[idx][0],'start':0.0 if num==1 else times[idx][0]}
   if override:
    off=0
    for chunk in timeline:
     if off==idx:
      row['anchor_audio_seconds']=chunk['start'];row['start']=0.0 if num==1 else chunk['start'];row['timing_method']='exact_chunk_boundary';break
     off+=len(norm(chunk['spoken_text']))
    row['review']=override['review']
   # Unmatched ASR anchor words require inspection, unless using exact chunk boundary.
   if row.get('timing_method')!='exact_chunk_boundary' and any(x['source_range'][0]<=idx<x['source_range'][1] and x['span_seconds']>2 for x in uncertain):report.append({'chapter':ch,'scene':num,'timing_warning':row})
   scene_rows.append(row)
  for i,s in enumerate(scene_rows):
   s['end']=scene_rows[i+1]['start'] if i+1<len(scene_rows) else a['duration'];assert s['end']>s['start']
   s['frame_start']=round(s['start']*2);s['frame_end']=round(s['end']*2);assert s['frame_end']>s['frame_start']
  # Use original source punctuation/spelling, not ASR spelling; word-level alignment drives timings.
  cues=[];offset=0
  for text in texts:
   spans=list(re.finditer('[а-яa-z0-9]+',text.lower().replace('ё','е')));assert len(spans)==len(norm(text))
   if not spans:continue
   units=[]
   for j,m in enumerate(spans):
    begin=0 if j==0 else m.start();end=spans[j+1].start() if j+1<len(spans) else len(text)
    units.append((text[begin:end],times[offset+j][0],times[offset+j][1]))
   current='';start=None;end=None
   for part,a0,b0 in units:
    if current and (len(current)+len(part)>86 or b0-start>6):
     cues.append([start,max(start+.02,end),current.strip()]);current='';start=None
    if start is None:start=a0
    current+=part;end=b0
    if len(current)>28 and re.search(r'[.!?…][»”"\s]*$',current):
     cues.append([start,max(start+.02,end),current.strip()]);current='';start=None
   if current.strip():cues.append([start,max(start+.02,end),current.strip()])
   offset+=len(spans)
  assert offset==len(tokens) and norm(' '.join(c[2] for c in cues))==tokens
  for i,c in enumerate(cues):
   c[0]=round(max(0,c[0]),3);c[1]=round(min(a['duration'],c[1]),3)
   if i and cues[i-1][1]>c[0]:cues[i-1][1]=c[0]
   assert c[1]>c[0],(ch,i,c)
  job=OUT/f'ch{ch:02}';job.mkdir(parents=True,exist_ok=True)
  (job/'subtitles.srt').write_text(''.join(f'{i}\n{ts(a0)} --> {ts(b0)}\n{t}\n\n' for i,(a0,b0,t) in enumerate(cues,1)))
  filename=Path(delivery['path']).stem+'.mp4'
  m={'chapter':ch,'file':filename,'audio_source':str((p/a['file']).relative_to(W)),'audio_sha256':a['sha256'],'audio_bytes':a['bytes'],'duration':a['duration'],'source_sha256':a['source_script_sha256'],'transcript_sha256':sha(p/'transcript.json'),'timeline_sha256':sha(p/'timeline.json'),'subtitle_sha256':sha(job/'subtitles.srt'),'subtitle_cues':len(cues),'source_word_count':len(tokens),'scenes':scene_rows,'alignment_uncertainties':uncertain,'fps':2,'crf':26,'gop':60,'width':1920,'height':1080,'watermark':'github.com/anatolix/narrator','approved_for_render':False}
  save(job/'manifest.json',m);manifests.append(m)
  print(ch,len(scene_rows),len(cues),len(uncertain),flush=True)
 save(OUT/'anchor-review.json',report)
 save(OUT/'summary.json',{'chapters':42,'scenes':178,'duration':sum(m['duration'] for m in manifests),'audio_bytes':sum(m['audio_bytes'] for m in manifests),'anchors_requiring_review':report})
 print('REVIEW',json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':prepare()
