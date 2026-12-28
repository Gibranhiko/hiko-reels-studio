import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from reel import Project, ff, read, write
from providers import generate
from spending import limit
from workflows import create, size, keep_ranges, deliver, prepare_camera
from estudio import budget


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make(self, mode='story'):
        base = create(mode,mode,root=self.root)
        return Project(base/'proyecto.json')

    def tone(self,p,length=1):
        ff(['-f','lavfi','-i',f'sine=duration={length}',p.root/'audio/narracion.wav'])

    def test_presets(self):
        for mode in ['story','presenter','documentary','custom']:
            p=self.make(mode)
            self.assertEqual(p.c['workflow'],mode)
            self.assertEqual(p.c['generation']['budget_usd'],0)
            with self.assertRaises(FileExistsError):
                self.make(mode)
        self.assertEqual(size('16:9',1080),(1920,1080))
        self.assertEqual(size('9:16',1080),(1080,1920))
        self.assertEqual(size('1:1',1080),(1080,1080))
        with self.assertRaises(ValueError):
            create('../oops','story',root=self.root)

    def test_assets_and_voice(self):
        p=self.make()
        with self.assertRaises(FileNotFoundError) as err:
            p.check()
        for x in ['.png','.wav','.srt']:
            self.assertIn(x,str(err.exception))
        p.c['subtitles']=None
        (p.root/'imagenes/01_inicio.png').touch()
        self.tone(p,15)
        with self.assertRaisesRegex(ValueError,'Voz de'):
            p.check()

    def test_video_only_cover_and_chapters(self):
        p=self.make('documentary')
        self.tone(p)
        ff(['-f','lavfi','-i','color=c=blue:s=160x90:d=1','-c:v','libx264',p.root/'fuentes/clip.mp4'])
        p.c['scenes']=[dict(id='shot',start=0,end=1,chapter='Inicio',video='fuentes/clip.mp4')]
        p.c['subtitles']=None
        p.c['video'].update(width=160,height=90)
        write(p.root/'proyecto.json',p.c)
        path=Path(deliver(Project(p.root/'proyecto.json'))['folder'])
        self.assertEqual((path/'capitulos.txt').read_text(encoding='utf8'),'00:00 Inicio\n')
        self.assertTrue((path/'portada.jpg').stat().st_size)
        self.assertTrue((path/'reel-final-limpio.mp4').is_file())
        self.assertFalse((path/'reel-final-subtitulado.mp4').exists())

    def test_camera_review(self):
        p=self.make('presenter')
        ff(['-f','lavfi','-i','testsrc2=size=160x90:rate=30:duration=2',
            '-f','lavfi','-i','sine=duration=2','-c:v','libx264','-c:a','aac',p.root/'fuentes/camara.mp4'])
        cuts=[[0,.5],[1,2]]
        result=prepare_camera(p,'fuentes/camara.mp4',cuts=cuts)
        self.assertEqual(result['duration'],1.5)
        self.assertFalse((p.root/'audio/narracion.wav').exists())
        prepare_camera(p,'fuentes/camara.mp4',cuts=cuts,apply=True)
        fresh=Project(p.root/'proyecto.json')
        self.assertEqual(fresh.check()['scenes'],2)
        self.assertEqual(fresh.c['scenes'][1]['seek'],1)
        with self.assertRaises(ValueError):
            prepare_camera(fresh,'fuentes/camara.mp4',apply=True)
        self.assertEqual(keep_ranges(4,[(1,3)],.25),[(0,1.25),(2.75,4)])

    def test_approval_and_shared_budget(self):
        p=self.make()
        p.c['providers'].update(voice='elevenlabs',video='fal')
        p.c['generation'].update(budget_usd=1,tts_usd_per_1000=10,tts_max_characters=100)
        plan=read(p.root/'guion/direccion.json')
        plan['voice_id']='demo'
        write(p.root/'guion/direccion.json',plan)
        write(p.root/'proyecto.json',p.c)
        write(p.root/'registros/generacion/sample.json',{'reserved_usd':.99})
        self.assertFalse(budget(p.root)['within_cap'])
        with patch('requests.sessions.Session.request',side_effect=AssertionError('network')):
            with self.assertRaisesRegex(ValueError,'approve'):
                generate(p,'tts',None)
            with patch.dict(os.environ,{'ELEVENLABS_API_KEY':'demo'}):
                with self.assertRaisesRegex(ValueError,'budget'):
                    generate(p,'tts',None,True)
        write(p.root/'audio/tts-solicitud.json',{'reserved_usd':.01})
        with self.assertRaises(ValueError):
            limit(p.root,p.c['generation'],.01)

    def test_simulated_tts_reuses_receipt(self):
        import base64
        from unittest.mock import Mock
        p=self.make()
        p.c['providers']['voice']='elevenlabs'
        p.c['generation'].update(budget_usd=2,tts_usd_per_1000=1,tts_max_characters=100)
        plan=read(p.root/'guion/direccion.json')
        plan.update(voice_id='fixture',scenes=[{'id':'01_inicio','narration':'Hola'}])
        write(p.root/'guion/direccion.json',plan)
        ff(['-f','lavfi','-i','sine=duration=1',p.root/'sample.mp3'])
        response=Mock(status_code=200,headers={})
        response.json.return_value={'audio_base64':base64.b64encode((p.root/'sample.mp3').read_bytes()),
            'alignment':{'characters':list('Hola'),'character_start_times_seconds':[0,.1,.2,.3],
                         'character_end_times_seconds':[.1,.2,.3,.4]}}
        with patch.dict(os.environ,{'ELEVENLABS_API_KEY':'demo'}),patch('requests.post',return_value=response) as post:
            generate(p,'tts',None,True)
            generate(p,'tts',None,True)
            self.assertEqual(post.call_count,1)
        self.assertIn('Hola',(p.root/'audio/subtitulos.srt').read_text())
        self.assertEqual(budget(p.root)['reserved_usd'],.004)

    def test_simulated_fal(self):
        from unittest.mock import Mock
        p=self.make()
        p.c['providers']['video']='fal'
        p.c['generation']['budget_usd']=1
        p.c['generation']['fal']['scenes']={'01_inicio':'slow pan'}
        (p.root/'imagenes/01_inicio.png').write_bytes(b'test')
        price=Mock()
        price.json.return_value={'prices':[{'unit':'second','unit_price':.12,'currency':'USD'}]}
        response=Mock(status_code=202)
        response.json.return_value={'request_id':'test-job'}
        with patch.dict(os.environ,{'FAL_KEY':'demo'}),patch('requests.get',return_value=price),patch('requests.post',return_value=response) as post:
            generate(p,'fal-submit','01_inicio',True)
            with self.assertRaises(RuntimeError):
                generate(p,'fal-submit','01_inicio',True)
            self.assertEqual(post.call_count,1)
            self.assertFalse(post.call_args.kwargs['json']['generate_audio'])
