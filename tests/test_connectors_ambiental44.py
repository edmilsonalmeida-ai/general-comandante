from dataclasses import replace
from hashlib import sha256
import unittest
from general_executor import connectors_ambiental44 as env

MAP = (
    "<p>Coleção 11: 1985 a 2025</p><table><tr>"
    f"<td>{env.MAP_TABLE}</td><td>Biomas, estados e municípios brasileiros</td>"
    "<td>Estatísticas em hectare (ha) por classe de cobertura e uso da terra. "
    "Coleção 11 do MapBiomas 30m</td><td>v1 - Publicada em 12 de agosto de 2026</td>"
    "</tr></table>"
)
PRODES = ("<p>Prodes é o sistema de monitoramento anual da supressão de vegetação nativa "
          "em todos os biomas brasileiros.</p>")
DETER = ("<p>Deter é o sistema de monitoramento diário. Alertas nos biomas Amazônia, "
         "Cerrado e Pantanal: alertas.</p>")


def doc(url, body):
    return env.Response(url, 200, "text/html; charset=utf-8", body.encode())


class EnvironmentalTests(unittest.TestCase):
    def test_default_disabled(self):
        client = env.EnvironmentalCataloguesLab()
        for f in (client.mapbiomas, client.prodes, client.deter):
            with self.assertRaisesRegex(env.CatalogueError, "transport_disabled"):
                f()

    def test_map_metadata_no_value(self):
        r = doc(env.MAP, MAP)
        calls = []
        client = env.EnvironmentalCataloguesLab(transport=lambda url: calls.append(url) or r)
        result = client.mapbiomas()
        self.assertEqual(calls, [env.MAP])
        m = result.metadata
        self.assertEqual((m.collection, m.year_start, m.year_end, m.unit, m.resolution_metres),
                         (11, 1985, 2025, "ha", 30))
        self.assertIsNone(m.value)
        self.assertIsNone(m.municipal_code)
        self.assertFalse(m.dataset_licence_verified)
        self.assertEqual(result.raw_sha256, sha256(r.body).hexdigest())
        self.assertEqual(result.origin, "injected_unverified")
        self.assertEqual(result.normalized_sha256, client.mapbiomas().normalized_sha256)

    def test_prodes_deter_distinction_and_unknown(self):
        p = env.parse_prodes(doc(env.PRODES, PRODES))
        d = env.parse_deter(doc(env.DETER, DETER))
        self.assertEqual(p.frequency, "anual")
        self.assertNotEqual(p.frequency, d.frequency)
        for m in (p, d):
            self.assertIsNone(m.value)
            self.assertIsNone(m.collection)
            self.assertIsNone(m.year_end)
            self.assertIsNone(m.unit)
            self.assertFalse(m.machine_interface_verified)
            self.assertEqual(m.dataset_status, "dataset_not_fetched")
            self.assertEqual(m.wfs_docs, env.WFS_DOCS)

    def test_no_cross_product(self):
        for fn, url, html in ((env.parse_prodes, env.PRODES, DETER),
                              (env.parse_deter, env.DETER, PRODES),
                              (env.parse_mapbiomas, env.MAP, PRODES)):
            with self.assertRaises(env.CatalogueError):
                fn(doc(url, html))

    def test_row_drift(self):
        for html in (MAP.replace("Coleção 11 do", "Coleção 10 do"),
                     MAP.replace("hectare (ha)", "km²"),
                     MAP.replace("1985 a 2025", "1985 a 2024"),
                     MAP.replace("12 de agosto", "13 de agosto"),
                     MAP.replace("<tr>", "<tr hidden>"),
                     MAP + MAP,
                     MAP.replace("municípios brasileiros</td>", "municípios brasileiros</td><td>outra</td>")):
            with self.subTest(html=html[:50]), self.assertRaises(env.CatalogueError):
                env.parse_mapbiomas(doc(env.MAP, html))

    def test_hidden_and_false_association(self):
        for html in (PRODES.replace("<p>", "<p aria-hidden='true'>"),
                     PRODES.replace("<p>", "<p style='display:none!important'>"),
                     PRODES.replace("em todos", "</p><p>em todos"),
                     "<div hidden>" + PRODES + "</div>"):
            with self.assertRaises(env.CatalogueError):
                env.parse_prodes(doc(env.PRODES, html))
        with self.assertRaises(env.CatalogueError):
            env.parse_deter(doc(env.DETER, DETER.replace("alertas.", "avisos.").replace("Alertas", "Avisos")))

    def test_transport_fail_closed(self):
        r = doc(env.MAP, MAP)
        for bad in (replace(r, status=403), replace(r, status=400), replace(r, status=503),
                    replace(r, status=True), replace(r, url=env.MAP+"?redirect=1"),
                    replace(r, content_type="application/zip"),
                    replace(r, content_type="text/html; charset=iso-8859-1"),
                    replace(r, content_type="text/html; charset=utf-8; charset=utf-8"),
                    replace(r, body=b"x"*(env.MAX_BYTES+1)),
                    replace(r, body=b"\xff"), replace(r, encoding="gzip")):
            with self.assertRaises(env.CatalogueError):
                env.parse_mapbiomas(bad)
