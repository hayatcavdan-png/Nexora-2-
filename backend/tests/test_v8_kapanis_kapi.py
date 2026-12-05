"""Kapanış görevi 2: lab ↔ canlı ORTAK karar kapısı (model girdisi, dolu küme, ≥ 10 bağımsız aile), serileştirilmiş artefakt."""
import json, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

import havuz_lab as L
from nexora import gosterge_havuzu as GH


def _model(kumeler):
    return dict(kumeler=[dict(uyeler=u) for u in kumeler], agirlik=[0.7 * (-1) ** i for i in range(len(kumeler))], sabit=0.01,
                esik=0.0, kural="v2", formul_surum="8.0.2")


class OrtakKapi(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(5)
        aileler = sorted({GH.AILE[k] for k in GH.YON_SIRA})
        self.kumeler = [[k for k in GH.YON_SIRA if GH.AILE[k] == a][:3] for a in aileler]        # 8 aile × ≤ 3 üye
        self.V = rng.choice([-1, 0, 1, L.EKSIK], size=(4000, len(GH.YON_SIRA)), p=[.3, .2, .3, .2]).astype(np.int8)

    def _canli(self, V, m):
        out = []
        for row in V:
            g = {k: (None if row[GH.YON_I[k]] == L.EKSIK else int(row[GH.YON_I[k]])) for k in GH.YON_SIRA}
            with mock.patch.object(GH, "oylar", lambda _g, g=g: g):
                k = m.karar({})
            out.append(None if k is None else k["yon"])
        return out

    def test_lab_ve_canli_ayni_kapi_ve_karar(self):
        ON = GH.EN_AZ_AILE
        for en_az in (3, 8, ON):                                          # 10: mevcut 8 aile taksonomisinde hep ABSTAIN
            with mock.patch.object(GH, "EN_AZ_AILE", en_az):
                km = L.kapi_maskesi(self.V, self.kumeler, aile_zorunlu=True)
                m = GH.HavuzModeli(json.loads(json.dumps(_model(self.kumeler))))       # serileştirilmiş artefakt
                X = L.kume_matrisi(self.V, self.kumeler)
                w = np.array([m.b] + m.w); yon, _ = L.yonler(w, X, m.esik); yon = np.where(km, yon, 0)
                canli = self._canli(self.V, m)
                self.assertEqual([c is not None for c in canli], km.tolist())
                self.assertEqual([c for c in canli if c is not None], yon[km].tolist())
                if en_az == ON: self.assertFalse(km.any())

    def test_dolu_kume_bagimsiz_aile_yerine_gecmez(self):
        tek_aile = [[k] for k in GH.YON_SIRA if GH.AILE[k] == "trend"][:12]           # 12 dolu küme, 1 aile
        V = np.ones((5, len(GH.YON_SIRA)), np.int8)
        self.assertFalse(L.kapi_maskesi(V, tek_aile, aile_zorunlu=True).any())
        self.assertFalse(GH.HavuzModeli(_model(tek_aile)).aile_yeterli)
        self.assertEqual(GH.modeller(dict(gruplar=dict(hl=dict(hucreler=[dict(tf=900, durum="golge", model=_model(tek_aile))]))), "hl"), {})


if __name__ == "__main__":
    unittest.main()


class TamIzgara(unittest.TestCase):
    def test_bosluk_sifir_getiri_sayilir(self):
        t = np.array([0, 60, 600], np.int64); o = dict(_r=np.array([1.0, 1.0, 1.0]))
        self.assertEqual(L._bagimli("getiri", o, t)["n"], 3)
        self.assertEqual(L._bagimli("getiri", o, t, 60)["n"], 11)               # 0..600 dakikalık tam ızgara
