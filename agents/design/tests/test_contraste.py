"""Verifica pares prescritos nos tokens; não certifica páginas nem estados completos."""
import re
import unittest
from pathlib import Path
CSS = (Path(__file__).resolve().parents[1] / 'tokens.css').read_text()
def palette(selector):
    pairs = {}
    for block in re.findall(re.escape(selector) + r'\{([^}]*)\}', CSS):
        pairs.update(re.findall(r'--([\w-]+):\s*(#[\da-fA-F]{6})', block))
    return pairs

def luminance(color):
    channels = [int(color[i:i+2], 16)/255 for i in (1,3,5)]
    channels = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
    return sum(v*w for v,w in zip(channels, (.2126,.7152,.0722)))

def contrast(a,b):
    a,b=sorted((luminance(a),luminance(b)))
    return (b+.05)/(a+.05)

class Contraste(unittest.TestCase):
    def test_textos_ambos_temas(self):
        base=palette(':root')
        for selector in (':root','.dark'):
            theme=base | palette(selector)
            for ink in ('text','muted'):
                for bg in ('surface','canvas'):
                    with self.subTest(theme=selector,ink=ink,bg=bg):
                        self.assertGreaterEqual(contrast(theme[ink],theme[bg]),4.5)
    def test_acao_e_estados(self):
        base=palette(':root')
        for selector in (':root','.dark'):
            t=base | palette(selector)
            ink='#ffffff' if selector==':root' else '#14203a'
            for bg in ('brand','brand-hover'):
                self.assertGreaterEqual(contrast(ink,t[bg]),4.5)
            self.assertGreaterEqual(contrast(t['info-text'],t['info-bg']),4.5)
            self.assertGreaterEqual(contrast(t['danger-text'],t['danger-bg']),4.5)
    def test_contorno_e_foco(self):
        base=palette(':root')
        for selector in (':root','.dark'):
            t=base | palette(selector)
            for ink in ('control','focus'):
                for bg in ('surface','canvas'):
                    self.assertGreaterEqual(contrast(t[ink],t[bg]),3)
    def test_formula_referencia(self):
        self.assertEqual(contrast('#000000','#ffffff'),21)
        self.assertEqual(contrast('#123456','#123456'),1)
if __name__=='__main__': unittest.main()
