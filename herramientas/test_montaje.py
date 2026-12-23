import unittest
import numpy as np
from montaje import Timeline, RATE, STEP

class TestMontaje(unittest.TestCase):
    def test_sync(self):
        t=Timeline()
        t.cut(2,3,[(2,'Mi [historia]')])
        t.cut(0,.5,source='pausa')
        t.cut(4,5,[(4,'Una|prueba')])
        v=t.voice({'cam':(np.ones(5*RATE),0)})
        self.assertEqual(len(v),t.frames*STEP)
        self.assertFalse(v[RATE:RATE+RATE//2].any())
        self.assertEqual(t.subs()[1][1],1.5)
        self.assertIn('15*gte(N,30)',t.filters())
    def test_lines(self):
        t=Timeline()
        t.cut(0,1,[(0,'A|B|C')])
        with self.assertRaises(ValueError):t.subs()
    def test_overlap(self):
        t=Timeline()
        t.cut(3,5)
        t.cut(4,6)
        with self.assertRaises(ValueError):t.filters()
    def test_offset(self):
        t=Timeline()
        t.cut(0,1)
        with self.assertRaises(ValueError):t.voice({'cam':(np.zeros(RATE),.1)})
