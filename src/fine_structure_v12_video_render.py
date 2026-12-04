"""Cloud-only renderer. Never synthesizes, edits sources, or publishes publicly."""
import hashlib,json,subprocess,sys,time
from pathlib import Path

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def load(p):return json.loads(Path(p).read_text())
def save(p,d):Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def run(cmd,log):
 with open(log,'ab') as f:subprocess.run(cmd,stdout=f,stderr=f,check=True)
def probe(p):return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(p)]))
def render(job):
 job=Path(job).resolve();assert job.parent.name=='fine-structure-v12EL-video' and (job.parent/'OWNED_BY_V12EL_VIDEO').exists()
 m=load(job/'manifest.json');assert m['approved_for_render'] and (m['fps'],m['crf'],m['gop'])==(2,26,60)
 assert sha(job/'audio.mp3')==m['audio_sha256'] and sha(job/'subtitles.srt')==m['subtitle_sha256']
 duration=float(probe(job/'audio.mp3')['format']['duration']);assert abs(duration-m['duration'])<.1
 final=job/'output.mp4';qc=job/'qc.json'
 if qc.exists():
  q=load(qc);assert q['manifest_sha256']==sha(job/'manifest.json') and q['sha256']==sha(final);return
 segments=[]
 for row in m['scenes']:
  img=Path('/home/ubuntu/vid/img-linked')/row['image'];assert sha(img)==row['image_sha256']
  frames=row['frame_end']-row['frame_start'];out=job/f"scene{row['scene']:02}.mp4";rec=out.with_suffix('.json')
  fingerprint={'image':row['image_sha256'],'frames':frames,'fps':2,'crf':26,'gop':60,'renderer_sha256':sha(__file__)}
  if rec.exists() and out.exists():
   r=load(rec);assert r['fingerprint']==fingerprint and sha(out)==r['sha256']
  else:
   tmp=out.with_suffix('.tmp.mp4')
   run(['ffmpeg','-nostdin','-v','warning','-y','-loop','1','-framerate','2','-i',str(img),'-vf','scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1','-an','-r','2','-frames:v',str(frames),'-c:v','libx264','-preset','veryfast','-crf','26','-g','60','-bf','0','-threads','2','-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)],job/'ffmpeg.log')
   assert int(probe(tmp)['streams'][0]['nb_frames'])==frames;tmp.replace(out);save(rec,{'fingerprint':fingerprint,'sha256':sha(out)})
  segments.append((out,frames));print('SCENE',m['chapter'],row['scene'],frames,flush=True)
 (job/'concat.txt').write_text(''.join(f"file '{p.name}'\nduration {frames/2:.9f}\n" for p,frames in segments))
 tmp=job/'output.tmp.mp4'
 run(['ffmpeg','-nostdin','-v','warning','-y','-f','concat','-safe','0','-i',str(job/'concat.txt'),'-i',str(job/'audio.mp3'),'-i',str(job/'subtitles.srt'),'-map','0:v:0','-map','1:a:0','-map','2:s:0','-c:v','copy','-c:a','aac','-b:a','128k','-c:s','mov_text','-metadata:s:s:0','language=rus','-metadata:s:s:0','title=Русские субтитры','-disposition:s:0','0','-t',str(duration),'-movflags','+faststart',str(tmp)],job/'ffmpeg.log')
 p=probe(tmp);streams=p['streams'];assert len(streams)==3
 video=next(s for s in streams if s['codec_type']=='video');audio=next(s for s in streams if s['codec_type']=='audio');subs=next(s for s in streams if s['codec_type']=='subtitle')
 assert (video['width'],video['height'],video['r_frame_rate'])==(1920,1080,'2/1')
 assert abs(float(video['duration'])-duration)<1 and abs(float(audio['duration'])-duration)<.2 and abs(float(p['format']['duration'])-duration)<1
 assert subs['codec_name']=='mov_text' and subs['tags']['language']=='rus'
 run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(tmp),'-map','0:v:0','-map','0:a:0','-f','null','-'],job/'decode.log')
 extracted=job/'extracted.srt';run(['ffmpeg','-nostdin','-v','error','-y','-i',str(tmp),'-map','0:s:0',str(extracted)],job/'ffmpeg.log')
 def cues(p):
  import re
  return [x.strip().split('\n',2)[2] for x in re.split(r'\n\s*\n',Path(p).read_text().strip()) if len(x.strip().split('\n',2))==3]
 assert cues(extracted)==cues(job/'subtitles.srt'),'Subtitle content changed during mux'
 tmp.replace(final)
 save(qc,{'chapter':m['chapter'],'sha256':sha(final),'bytes':final.stat().st_size,'manifest_sha256':sha(job/'manifest.json'),'renderer_sha256':sha(__file__),'audio_input_sha256':m['audio_sha256'],'subtitle_sha256':m['subtitle_sha256'],'duration':float(p['format']['duration']),'audio_duration':float(audio['duration']),'video_duration':float(video['duration']),'full_decode':'PASS','subtitle_roundtrip':'PASS','scenes':len(segments),'frames':sum(x[1] for x in segments),'completed':time.time()})
 print('RENDER_QC_PASS',m['chapter'],final.stat().st_size,flush=True)
if __name__=='__main__':render(sys.argv[1])
