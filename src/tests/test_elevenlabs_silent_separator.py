import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import elevenlabs_chapter_audio as a

class SilentSeparatorTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.old=(a.ROOT,a.PLAN);self.addCleanup(self.restore)
  a.ROOT=Path(self.tmp.name);a.PLAN={'model_id':'eleven_v4','language_code':'ru','voice_settings':{},'output_format':'mp3_44100_128'}
  self.c={'id':11,'spoken_text':'[]','text':'[measured] []','voice_id':'test','gap_after':.5}
 def restore(self):a.ROOT,a.PLAN=self.old
 def test_exact_separator(self):self.assertTrue(a.is_silent_separator(self.c))
 def test_no_arbitrary_empty_or_punctuation(self):
  for text in ['', '...', '[laughs]', '[] слово', 'Слово.']:
   self.assertFalse(a.is_silent_separator({**self.c,'spoken_text':text}))
 def test_cannot_render_lexical_content_as_silence(self):
  with self.assertRaises(AssertionError):a.render_silent_separator({**self.c,'spoken_text':'Нет.'})
 def test_local_cache_and_no_extra_frames(self):
  with patch('requests.sessions.Session.request',side_effect=AssertionError('No network for silence')):
   a.render_silent_separator(self.c)
  self.assertTrue(a.valid(self.c));self.assertEqual(a.chunk_pcm(self.c),b'')
  _,audio,r=a.entry(self.c);receipt=json.loads(r.read_text())
  self.assertTrue(receipt['local_silence']);self.assertIsNone(receipt['request_id']);self.assertEqual(receipt['character_cost'],'0')
  self.assertEqual(round(self.c['gap_after']*44100)+len(a.chunk_pcm(self.c))//2,22050)
  a.run(['ffmpeg','-v','error','-i',str(audio),'-f','null','-'])
 def test_bad_provenance_rejected(self):
  a.render_silent_separator(self.c);_,_,r=a.entry(self.c);d=json.loads(r.read_text());d.pop('local_silence');a.write(r,d)
  with self.assertRaises(AssertionError):a.chunk_pcm(self.c)
 def test_cannot_silence_speech_with_fake_receipt(self):
  c={**self.c,'spoken_text':'Нет.','text':'Нет.'};_,_,r=a.entry(c);a.write(r,{'local_silence':True})
  with self.assertRaises(AssertionError):a.chunk_pcm(c)
 def test_cache_tampering_invalid(self):
  a.render_silent_separator(self.c);_,audio,_=a.entry(self.c);audio.write_bytes(b'changed');self.assertFalse(a.valid(self.c))

if __name__=='__main__':unittest.main()
