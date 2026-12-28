import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from reel import Project, ff, read, write
from providers import submit, tts, queue_url


class PipelineTest(unittest.TestCase):
    def test_render_short_scene_video_dissolve_audio_and_clean(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            ff(['-f','lavfi','-i','color=c=red:s=64x96:d=1','-frames:v','1',root/'image.bmp'])
            ff(['-f','lavfi','-i','color=c=blue:s=64x96:r=24:d=1','-c:v','libx264',root/'video.mp4'])
            ff(['-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','1.5',root/'voice.wav'])
            (root/'sub.srt').write_text('1\n00:00:00,000 --> 00:00:01,400\nPrueba\n')
            config={'video':{'width':64,'height':96,'fps':24,'oversample':1},
                'voice':{'file':'voice.wav'},'subtitles':{'file':'sub.srt','style':'FontSize=10'},
                'audio':{'sample_rate':48000,'effects':[]},'scenes':[
                    {'id':'a','start':0,'end':.5,'image':'image.bmp'},
                    {'id':'b','start':.5,'end':1,'image':'image.bmp','video':'video.mp4','dissolve_seconds':.25},
                    {'id':'c','start':1,'end':1.5,'image':'image.bmp'}]}
            path=root/'proyecto.json'; write(path,config); p=Project(path)
            p.render()
            report=read(root/'exportaciones/verificacion.json')
            self.assertEqual(report['new_paid_api_calls'],0)
            self.assertEqual(len(report['outputs']),2)
            self.assertTrue(all(v['decoded_entire_file'] for v in report['outputs'].values()))
            import io
            from contextlib import redirect_stdout
            (root/'sub.srt').write_text('1\n00:00:00,000 --> 00:00:01,400\nOtra prueba\n')
            log=io.StringIO()
            with redirect_stdout(log):
                p.render()
            self.assertEqual(log.getvalue().count('Reused scene'),3)
            from studio import clean
            self.assertGreater(clean(root, True)['removed_bytes'], 0)
            self.assertTrue((root/'exportaciones/reel-final-limpio.mp4').is_file())
            self.assertTrue((root/'voice.wav').is_file())
            config['scenes'][1]['start']=.4; write(path,config)
            with self.assertRaises(ValueError): Project(path).check()
            with self.assertRaises(ValueError): p.asset('../outside.wav')

    def test_paid_operations_reuse_approved_assets_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            (root/'voice.wav').touch(); (root/'clip.mp4').touch()
            write(root/'direction.json',{'scenes':[]})
            write(root/'proyecto.json',{'video':{'width':64,'height':96,'fps':24},
                'voice':{'file':'voice.wav','direction':'direction.json'},
                'scenes':[{'id':'a','end':1,'video':'clip.mp4'}]})
            p=Project(root/'proyecto.json')
            with patch('requests.post',side_effect=AssertionError('Unexpected paid call')):
                tts(p); submit(p,'a')
            for url in ('http://queue.fal.run/test','https://queue.fal.run.evil.test/a','https://evil.test/a'):
                with self.assertRaises(ValueError): queue_url(url)

    def test_duplicate_fal_receipt_and_budget_block_before_network(self):
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            config={'video':{'width':64,'height':96,'fps':24},'scenes':[{'id':'a','end':1}],
                'generation':{'budget_usd':1,'historical_reserved_usd':1,
                    'fal':{'seconds':5,'reserved_usd_per_second':.14,'scenes':{'a':'blink'}}}}
            write(root/'proyecto.json',config); p=Project(root/'proyecto.json')
            target=root/'registros/generacion/a.json'; write(target,{'status':'SUBMISSION_UNKNOWN'})
            with patch('requests.post',side_effect=AssertionError('Unexpected paid call')), patch('requests.get',side_effect=AssertionError('Unexpected network')):
                with self.assertRaises(RuntimeError): submit(p,'a')
                target.unlink()
                with patch.dict('os.environ',{'FAL_KEY':'fake-test-key'}):
                    with self.assertRaisesRegex(ValueError,'budget'): submit(p,'a')


if __name__=='__main__': unittest.main()
