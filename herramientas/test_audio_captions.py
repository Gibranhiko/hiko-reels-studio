import unittest
import numpy as np
from ambience import mix_ambiences
from captions import build_cues

class SoundAndCaptionTest(unittest.TestCase):
    def test_rain_has_no_spill_and_smooth_gain(self):
        spec={'id':'rain','file':'rain.wav','start':1,'relative_db':-20,
            'envelope':[[0,0],[1,0],[1.5,1],[2.5,1],[3,0],[4,0]]}
        decoder=lambda path,filters:np.ones((400,2),dtype=np.float32)
        track,report=mix_ambiences([spec],lambda x:x,decoder,400,100,-20)
        self.assertTrue(np.all(track[:100]==0))
        self.assertTrue(np.all(track[300:]==0))
        self.assertTrue(np.allclose(track[150:250],.01,atol=1e-6))
        self.assertGreater(track[125,0],0)
        self.assertLess(track[125,0],track[150,0])
        self.assertEqual(report[0]['target_relative_db'],-20)

    def test_subtitles_keep_words_and_never_three_lines(self):
        words='En verano buscamos señales de radio bajo un cielo completamente despejado.'.split()
        events=[dict(text=w.rstrip('.'),caption=w,start=i*.25,end=i*.25+.2,scene='a') for i,w in enumerate(words)]
        cues=build_cues(events)
        self.assertEqual(sum(len(c['words']) for c in cues),len(words))
        self.assertTrue(all(len(c['lines'])<=2 for c in cues))
        self.assertTrue(all(len(l)<=28 for c in cues for l in c['lines']))
        self.assertIn('verano',' '.join(l for c in cues for l in c['lines']))

if __name__=='__main__':unittest.main()
