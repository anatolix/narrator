import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('fs_el',Path(__file__).resolve().parents[1]/'fine_structure_elevenlabs.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ConversionTests(unittest.TestCase):
 def test_only_existing_stresses(self):
  self.assertEqual(m.convert_stress('Т+онкая структ+ура. +Арика, ёлка.'),'То́нкая структу́ра. А́рика, ёлка.')
 def test_malformed_markers_are_not_guessed(self):
  self.assertEqual(m.convert_stress('Прим+ьера +…или'),'Прим+ьера +…или')
 def test_lossless_spans(self):
  s='Он сказал: «Да!»  Потом ушёл. Что?\nНет… не сейчас. 3.14.'
  spans=m.sentence_spans(s)
  self.assertEqual(''.join(x[2] for x in spans),s)
  for a,b,t in spans:self.assertEqual(s[a:b],t)
 def test_initials_and_decimal(self):
  s='А. С. Пушкин считал 3.14. Потом остановился.'
  self.assertEqual(len(m.sentence_spans(s)),2)
 def test_soft_sign_normalization_preserves_letters(self):
  self.assertEqual(m.normalized('Ниссан Прим+ьера',{'before':'Прим+ьера','after':'Примье́ра'}),'Ниссан Примье́ра')
 def test_rewrite_forbidden(self):
  with self.assertRaises(ValueError):m.normalized('кот',{'before':'кот','after':'кит'})
 def test_ambiguous_normalization_forbidden(self):
  with self.assertRaises(ValueError):m.normalized('+… +…',{'before':'+…','after':'…'})
 def test_annotation_full_coverage(self):
  d={'chapter':1,'source':{'sha256':'x'},'segments':[{'id':1},{'id':2}]}
  a={'source_sha256':'x','review_method':'contextual_manual_read','segments':[{'id':1,'tags':['serious'],'direction':'Серьёзно.'}]}
  with self.assertRaises(ValueError):m.check_annotations(d,a)
 def test_annotation_hash_guard(self):
  d={'chapter':1,'source':{'sha256':'x'},'segments':[{'id':1}]}
  a={'source_sha256':'y','review_method':'contextual_manual_read','segments':[{'id':1,'tags':['serious'],'direction':'Серьёзно.'}]}
  with self.assertRaises(ValueError):m.check_annotations(d,a)
 def test_valid_annotation(self):
  d={'chapter':1,'source':{'sha256':'x'},'segments':[{'id':1}]}
  a={'source_sha256':'x','review_method':'contextual_manual_read','segments':[{'id':1,'tags':['serious'],'direction':'Серьёзно.'}]}
  self.assertEqual(len(m.check_annotations(d,a)),1)

class BookArtifactTests(unittest.TestCase):
 def test_all_42_chapters_round_trip(self):
  if not (m.DEFAULT_OUTPUT/'chapters/ch42/script.json').exists():self.skipTest('v12EL artifacts absent')
  result=m.validate()
  self.assertEqual(result['chapters'],42)
  self.assertEqual(result['phrases'],10378)
  self.assertEqual(result['source_blocks'],4020)
  self.assertEqual(result['stress_marks'],83152)
 def test_all_source_snapshots_unchanged(self):
  for p in (m.DEFAULT_OUTPUT/'source').glob('*.md'):
   self.assertEqual(p.read_bytes(),(m.DEFAULT_SOURCE/p.name).read_bytes(),p.name)
 def test_cast_and_chapter_authorization(self):
  cast=m.read_json(m.DEFAULT_OUTPUT/'cast.json')
  self.assertEqual(len(cast['roles']),62)
  if cast['status'].startswith('ASSIGNED'):
   self.assertTrue(all(r['voice_id'] and r['voice_name'] for r in cast['roles'].values()))
   production=m.read_json(m.DEFAULT_OUTPUT/'production.json')
   self.assertEqual(production['authorized_synthesis_chapters'],list(range(1,43)))
   self.assertEqual(production['execution_policy']['max_parallel_chapters'],2)
   self.assertEqual(production['execution_policy']['max_parallel_tts_requests'],2)
   self.assertTrue(production['execution_policy']['require_asr_review_before_delivery'])
   self.assertTrue(production['execution_policy']['publish_before_api'])
  else:
   self.assertTrue(all(r['voice_id'] is None for r in cast['roles'].values()))
 def test_human_md_for_every_chapter(self):
  for ch in range(1,43):
   human=m.DEFAULT_OUTPUT/'chapters'/f'ch{ch:02}'/'human.md'
   self.assertTrue(human.is_file(),str(human))
   text=human.read_text(encoding='utf-8')
   doc=m.read_json(m.DEFAULT_OUTPUT/'chapters'/f'ch{ch:02}'/'script.json')
   self.assertEqual(sum(line.startswith('> ') for line in text.splitlines()),len(doc['segments']))
 def test_no_synthesis_claim(self):
  for p in (m.DEFAULT_OUTPUT/'chapters').glob('ch*/script.json'):
   d=m.read_json(p)
   self.assertFalse(d['synthesis_allowed'])
   self.assertFalse(d['audio_verified'])
   self.assertEqual(d['synthesis_status'],'NOT_RUN_V12EL_SCRIPT_ONLY')

if __name__=='__main__':unittest.main()
