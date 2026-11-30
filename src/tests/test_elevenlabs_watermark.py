import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('pipeline',Path(__file__).resolve().parents[1]/'elevenlabs_video.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
class WatermarkTests(unittest.TestCase):
    def setUp(self):self.cfg={'width':1920,'height':1080}
    def test_old_jobs_unchanged(self):
        self.assertEqual(p.scene_video_filter(self.cfg),'scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1')
    def test_link_and_style(self):
        vf=p.scene_video_filter(self.cfg,True)
        self.assertIn('github.com/anatolix/narrator',vf)
        self.assertIn('fontsize=26:fontcolor=white@0.85:borderw=2:bordercolor=black@0.6:x=w-text_w-24:y=h-text_h-18',vf)
        self.assertNotEqual(vf,p.scene_video_filter(self.cfg))
    def test_portrait_preserved(self):
        vf=p.scene_video_filter(dict(self.cfg,image_fit='contain',narrator_watermark=True))
        self.assertIn('pad=1920:1080',vf);self.assertNotIn('crop=',vf);self.assertIn('drawtext=',vf)
if __name__=='__main__':unittest.main()
