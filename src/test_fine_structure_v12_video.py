import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import fine_structure_v12_video_prepare as p
import fine_structure_v12_video_queue as q
class VideoTests(unittest.TestCase):
 def test_alignment_preserves_source(self):
  source=p.norm('Год две тысячи семнадцатый. Имя Чжан.')
  tr={'words':[{'text':t,'type':'word','start':i,'end':i+.5} for i,t in enumerate(['Год','2017.','Имя','Джан.'])]}
  times,uncertain=p.aligned(source,tr,5)
  self.assertEqual(len(source),len(times));self.assertTrue(all(b>=a for a,b in times));self.assertTrue(uncertain)
 def test_all_manifests(self):
  self.assertEqual(p.load(p.OUT/'anchor-review.json'),[])
  total=0
  for ch in range(1,43):
   job=p.OUT/f'ch{ch:02}';m=p.load(job/'manifest.json');sc=m['scenes'];total+=len(sc)
   self.assertEqual(sc[0]['start'],0);self.assertEqual(sc[-1]['end'],m['duration'])
   for i,s in enumerate(sc):
    self.assertGreater(s['frame_end'],s['frame_start']);self.assertNotEqual(s['anchor_method'],'NEEDS_REVIEW')
    if i:self.assertEqual(sc[i-1]['end'],s['start']);self.assertEqual(sc[i-1]['frame_end'],s['frame_start'])
   self.assertEqual(sum(s['frame_end']-s['frame_start'] for s in sc),round(m['duration']*2))
   raw=(job/'subtitles.srt').read_text();blocks=raw.strip().split('\n\n');text=' '.join(b.split('\n',2)[2] for b in blocks)
   timeline=p.load(p.ROOT/f'ch{ch:02}/timeline.json');self.assertEqual(p.norm(text),p.norm(' '.join(c['spoken_text'] for c in timeline)))
   self.assertEqual(len(blocks),m['subtitle_cues']);self.assertNotIn('\u0301',text)
  self.assertEqual(total,178)
 def test_refuses_different_remote_file(self):
  class Response:
   status_code=200
   def json(self):return {'sha256':'wrong','size':1}
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'video';f.write_bytes(b'local')
   with patch.object(q,'get',return_value=Response()):
    with self.assertRaisesRegex(AssertionError,'different existing'):q.deliver(None,f,'/test',Path(d)/'receipt.json')
 def test_uncertain_upload_not_repeated(self):
  class Response:status_code=404
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'video';f.write_bytes(b'local');r=Path(d)/'receipt.json';r.with_suffix('.pending.json').write_text('{}')
   with patch.object(q,'get',return_value=Response()):
    with self.assertRaisesRegex(RuntimeError,'Unresolved prior upload'):q.deliver(None,f,'/test',r)
if __name__=='__main__':unittest.main()
