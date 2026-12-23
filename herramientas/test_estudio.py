import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from estudio import profile, audit, cached, budget, check_srt, sheet
from reel import ff, write, Project
from captions import generate


class StudioTest(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.cfg=profile('presentador')

    def test_profiles(self):
        for key in ('negocios','memorias','literario','ficcion','presentador'):
            self.assertIn('brief',profile(key))
        with self.assertRaises(ValueError):
            profile('../secret')
        folder=self.root/'perfiles'
        write(folder/'ejemplos/presentador.json',self.cfg)
        write(folder/'locales/propio.json',{'extends':'presentador','anchor_y':1234,'caption_replacements':{'Ola':'Hola'}})
        cfg=profile('propio',self.root)
        write(self.root/'audio/timeline.json',{'word_events':[dict(scene='a',start=0,end=1,text='ola',caption='Ola.')]})
        generate(self.root,cfg)
        text=(self.root/'audio/subtitulos.ass').read_text()
        self.assertIn('540,1234',text)
        self.assertIn('Hola',text)

    def test_srt(self):
        s=self.root/'demo.srt'
        s.write_text('1\n00:00:00,000 --> 00:00:02,200\nA\nB\nC\n')
        self.assertEqual(len(check_srt(s,2,self.cfg)),2)

    def test_no_audio_and_corrupt(self):
        f=self.root/'bad.mp4'
        f.touch()
        self.assertTrue(audit(f,self.cfg)['errors'])
        ff(['-f','lavfi','-i','testsrc2=s=90x160:r=24:d=1','-c:v','libx264',f])
        self.assertTrue(audit(f,self.cfg)['errors'])

    def test_qc_and_proxy(self):
        f=self.root/'demo.mp4'
        ff(['-f','lavfi','-i','color=black:s=90x160:r=24:d=3','-f','lavfi','-i','sine=frequency=660:duration=3',
            '-c:v','libx264','-c:a','aac',f])
        report=audit(f,self.cfg)
        self.assertFalse(report['errors'],report)
        self.assertIsNotNone(report['lufs'])
        self.assertTrue({'black_start','freeze_start'}<={k for k,_ in report['events']})
        proxy,sub=cached(f,self.root/'tmp','proxy')
        self.assertTrue(proxy.is_file())
        samples=sheet(proxy.with_suffix('.jpg'),proxy)
        self.assertTrue(proxy.with_suffix('.jpg').is_file())
        self.assertEqual(samples[0],0)
        self.assertTrue(1<=len(samples)<=12)
        with patch('subprocess.run',side_effect=AssertionError('Duplicated proxy')):
            self.assertEqual(cached(f,self.root/'tmp','proxy'),(proxy,sub))
        f.write_bytes(b'different')
        self.assertNotEqual(cached(f,self.root/'tmp','transcripcion')[1],sub)

    def test_cost(self):
        write(self.root/'proyecto.json',{'scenes':[{'id':'x'}],'generation':{'budget_usd':0,
              'fal':{'seconds':5,'reserved_usd_per_second':.2,'scenes':{'x':'test'}}}})
        self.assertFalse(budget(self.root)['within_cap'])
        write(self.root/'registros/generacion/x.json',{'reserved_usd':1})
        report=budget(self.root)
        self.assertEqual((report['reserved_usd'],report['pending']),(1,[]))

    def test_duplicate_scene(self):
        p=self.root/'proyecto.json'
        write(p,{'video':{'fps':24,'width':90,'height':160},'scenes':[
            {'id':'a','start':0,'end':1},{'id':'a','start':1,'end':2}]})
        with self.assertRaisesRegex(ValueError,'duplicate'):
            Project(p).check()
