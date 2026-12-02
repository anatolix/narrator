import copy,hashlib,importlib.util,json,shutil,tempfile,unittest
from pathlib import Path
SRC=Path(__file__).resolve().parents[1]
def mod(name):
 s=importlib.util.spec_from_file_location(name,SRC/(name+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
m=mod('elevenlabs_chapter_audio');qmod=mod('elevenlabs_sequential')
class GuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
  root=SRC.parent/'books/fine-structure-elevenlabs-v12EL';prod=root/'production/ch01'
  for n in ['plan.json','source-script.json','cast.json']:shutil.copy2(prod/n,self.p/n)
  shutil.copy2(root/'chapters/ch01/human.md',self.p/'human.md')
  plan=json.loads((self.p/'plan.json').read_text());plan['human_sha256']=m.sha(self.p/'human.md');plan['output_name']='test.mp3';plan['title']='test'
  m.ROOT=self.p;m.PLAN=plan;m.EXPECTED_CHAPTER=1
 def test_valid(self):self.assertEqual(m.guard()['chapter'],1)
 def test_other_chapter(self):
  m.EXPECTED_CHAPTER=2
  with self.assertRaises(AssertionError):m.guard()
 def test_broader_permission(self):
  m.PLAN['authorized_chapters']=[1,2]
  with self.assertRaises(AssertionError):m.guard()
 def test_changed_text(self):
  m.PLAN['chunks'][0]['text']+=' X'
  with self.assertRaises(AssertionError):m.guard()
 def test_changed_voice(self):
  m.PLAN['chunks'][0]['voice_id']='other'
  with self.assertRaises(AssertionError):m.guard()
 def test_changed_human(self):
  (self.p/'human.md').write_text('changed')
  with self.assertRaises(AssertionError):m.guard()
 def test_changed_cast(self):
  (self.p/'cast.json').write_text('{}')
  with self.assertRaises(AssertionError):m.guard()
 def test_missing_segment(self):
  m.PLAN['chunks'][0]['segment_ids'].pop()
  with self.assertRaises(AssertionError):m.guard()
 def test_duplicate_segment(self):
  m.PLAN['chunks'][0]['segment_ids'].append(1)
  with self.assertRaises(AssertionError):m.guard()
 def test_explicit_synthesis_flag(self):
  with self.assertRaises(AssertionError):m.synthesize(False)
 def test_no_proof_no_paid_request(self):
  with self.assertRaises(FileNotFoundError):m.synthesize(True)
 def test_unverified_push_no_paid_request(self):
  (self.p/'prepush-proof.json').write_text(json.dumps({'chapter':1,'remote_verified':False}))
  with self.assertRaises(AssertionError):m.synthesize(True)
class PolicyTests(unittest.TestCase):
 def test_credit_low(self):
  q=qmod.Queue.__new__(qmod.Queue);self.assertTrue(q.low({'remaining':15000,'character_limit':91089}))
 def test_insufficient_full_chapter(self):
  q=qmod.Queue.__new__(qmod.Queue);self.assertTrue(q.low({'remaining':35000,'character_limit':91089},37975))
 def test_sufficient_full_chapter(self):
  q=qmod.Queue.__new__(qmod.Queue);self.assertFalse(q.low({'remaining':85497,'character_limit':91089},37975))
 def test_normalization(self):self.assertEqual(qmod.words('Ещё́, ещё.'),['еще','еще'])
if __name__=='__main__':unittest.main()
