"""Tests for catalogue-only INEP and FNDE adapters; no remote traffic."""
from dataclasses import asdict, replace
from hashlib import sha256
import unittest

from general_executor import connectors_educacao44 as ed

LICENSE = f'<a href="{ed.SITE_LICENSE}">{ed.LICENSE_LABEL}</a>'
INEP = (
    '<html><h1>2025</h1><p>Taxas de Distorção Idade-série</p>'
    '<time>Publicado em 26/02/2026 17h11</time>'
    f'<a href="{ed.TDI_UF_ZIP}">Brasil, regiões e Ufs</a>'
    f'<a href="{ed.TDI_MUNICIPIO_ZIP}">Municípios</a>'
    f'<a href="{ed.TDI_ROOT}TDI_2025_ESCOLAS.zip">Escolas</a>'
    + LICENSE + '</html>'
)
FNDE = (
    '<html><h1>O que se pode acessar?</h1>'
    '<time>Publicado em 11/08/2023 15:58</time>'
    '<time>Modificado em 05/03/2026 09:50</time>'
    + f'<p><strong>{ed.FNDE_PROGRAMS[0][1]}</strong> repasses financeiros mensais.</p>'
    + f'<p><strong>{ed.FNDE_PROGRAMS[1][1]}</strong> Dados anuais, transferências constitucionais e matrículas.</p>'
    + f'<p><strong>{ed.FNDE_PROGRAMS[2][1]}</strong> Execução financeira e prestação de contas.</p>'
    + LICENSE + '</html>'
)


def fixture(url, doc):
    return ed.CatalogueResponse(url, 200, "text/html; charset=utf-8", doc.encode("utf-8"))


class EducationCatalogueTests(unittest.TestCase):
    def test_disabled(self):
        for fetch in (ed.EducationCataloguesLab().inep_tdi_2025,
                      ed.EducationCataloguesLab().fnde_catalogue):
            with self.assertRaisesRegex(ed.CatalogueError, "transport_disabled"):
                fetch()
        with self.assertRaisesRegex(ed.CatalogueError, "invalid_transport"):
            ed.EducationCataloguesLab(transport="https://evil.test")

    def test_fixed_inep_links_no_observations(self):
        calls = []
        response = fixture(ed.INEP_URL, INEP)
        client = ed.EducationCataloguesLab(transport=lambda u: calls.append(u) or response)
        result = client.inep_tdi_2025()
        self.assertEqual(calls, [ed.INEP_URL])
        self.assertEqual([k.url for k in result.value.links],
                         [ed.TDI_UF_ZIP, ed.TDI_MUNICIPIO_ZIP])
        self.assertEqual(result.value.year, 2025)
        self.assertEqual(result.value.unit, "percentual")
        self.assertEqual(result.value.value_status, "dataset_not_fetched")
        self.assertIsNone(result.value.value)
        self.assertIsNone(result.value.numerator_count)
        self.assertIsNone(result.value.denominator_count)
        self.assertTrue(all(not k.dataset_license_verified for k in result.value.links))
        self.assertEqual(result.value.site_license_url, ed.SITE_LICENSE)
        self.assertEqual(result.evidence.transport, "injected_unverified")
        self.assertEqual(result.evidence.raw_sha256, sha256(response.body).hexdigest())
        self.assertEqual(result.evidence.raw_bytes, len(response.body))

    def test_fixed_fnde_programs_no_api_claim(self):
        calls = []
        client = ed.EducationCataloguesLab(
            transport=lambda u: calls.append(u) or fixture(u, FNDE))
        result = client.fnde_catalogue()
        self.assertEqual(calls, [ed.FNDE_URL])
        self.assertEqual([p.program for p in result.value.programs],
                         ["PNAE", "FUNDEB", "PDDE"])
        self.assertFalse(result.value.machine_data_interface_verified)
        self.assertEqual(result.value.data_status, "dataset_not_fetched")
        self.assertTrue(all(not p.dataset_license_verified for p in result.value.programs))
        self.assertEqual(result.value.public_repasses_reference, ed.FNDE_REPASSES_URL)

    def test_inep_drift_or_spoof_no_result(self):
        docs = (
            INEP.replace(ed.TDI_MUNICIPIO_ZIP, "https://evil.test/municipios.zip"),
            INEP.replace(ed.TDI_MUNICIPIO_ZIP, ed.TDI_MUNICIPIO_ZIP + "?token=x"),
            INEP.replace("Municípios", "Escolas"),
            INEP.replace("26/02/2026", "24/02/2026"),
            INEP.replace("<h1>2025</h1>", "<h1>2024</h1>"),
            INEP.replace("<a href=" + chr(34) + ed.TDI_MUNICIPIO_ZIP + chr(34) + ">Municípios</a>",
                         "<script>" + ed.TDI_MUNICIPIO_ZIP + "</script>"),
            INEP + f'<a href="{ed.TDI_MUNICIPIO_ZIP}">Municípios</a>',
        )
        for doc in docs:
            with self.subTest(doc=doc[:60]), self.assertRaises(ed.CatalogueError):
                ed.parse_inep_tdi_2025(fixture(ed.INEP_URL, doc))

    def test_license_missing_changed_duplicate(self):
        for doc in (INEP.replace(LICENSE, ""),
                    INEP.replace(ed.SITE_LICENSE, "https://evil.test/license"),
                    INEP.replace(LICENSE, LICENSE + LICENSE)):
            with self.subTest(doc=doc[:50]), self.assertRaisesRegex(
                    ed.CatalogueError, "site_license_not_confirmed"):
                ed.parse_inep_tdi_2025(fixture(ed.INEP_URL, doc))

    def test_fnde_program_drift_and_script(self):
        label = ed.FNDE_PROGRAMS[0][1]
        for doc in (FNDE.replace("<strong>" + label + "</strong>", ""),
                    FNDE.replace("<strong>" + label + "</strong>",
                                 "<script><strong>" + label + "</strong></script>"),
                    FNDE + "<strong>" + label + "</strong>",
                    FNDE.replace("05/03/2026", "05/03/2025")):
            with self.subTest(doc=doc[:50]), self.assertRaises(ed.CatalogueError):
                ed.parse_fnde_catalogue(fixture(ed.FNDE_URL, doc))

    def test_fnde_subject_drift(self):
        changed = FNDE.replace("repasses financeiros mensais.", "outro assunto.")
        with self.assertRaisesRegex(ed.CatalogueError, "fnde_subject_mismatch"):
            ed.parse_fnde_catalogue(fixture(ed.FNDE_URL, changed))

    def test_transport_guards(self):
        ok = fixture(ed.INEP_URL, INEP)
        cases = (
            replace(ok, url=ed.INEP_URL + "?q=x"),
            replace(ok, url=ed.FNDE_URL),
            replace(ok, status=True),
            replace(ok, status=503),
            replace(ok, content_type="application/zip"),
            replace(ok, encoding="gzip"),
            replace(ok, body=b""),
            replace(ok, body=b"x" * (ed.MAX_BYTES + 1)),
            replace(ok, body=b"\xff"),
        )
        for bad in cases:
            with self.subTest(status=bad.status, size=len(bad.body)), self.assertRaises(ed.CatalogueError):
                ed.parse_inep_tdi_2025(bad)
        with self.assertRaises(ed.CatalogueError):
            ed.parse_inep_tdi_2025({"body": ok.body})

    def test_duplicate_href_and_incomplete_structure(self):
        for doc in (INEP.replace("<a href=", "<a href=\"https://evil.test\" href=", 1),
                    INEP + "<script>unclosed",
                    INEP + "<a>unclosed"):
            with self.subTest(doc=doc[:50]), self.assertRaises(ed.CatalogueError):
                ed.parse_inep_tdi_2025(fixture(ed.INEP_URL, doc))

    def test_unknown_data_not_zero_and_hashes_stable(self):
        client = ed.EducationCataloguesLab(transport=lambda u: fixture(u, INEP))
        one, two = client.inep_tdi_2025(), client.inep_tdi_2025()
        self.assertEqual(one.evidence.normalized_sha256, two.evidence.normalized_sha256)
        self.assertEqual(one.evidence.raw_sha256, two.evidence.raw_sha256)
        self.assertEqual(asdict(one.value), asdict(two.value))
        other = ed.EducationCataloguesLab(transport=lambda u: fixture(u, INEP + " "))
        self.assertNotEqual(one.evidence.raw_sha256, other.inep_tdi_2025().evidence.raw_sha256)
        self.assertEqual(one.evidence.normalized_sha256,
                         other.inep_tdi_2025().evidence.normalized_sha256)

    def test_hidden_evidence(self):
        for attr in ('hidden', 'hidden="false"', 'aria-hidden="TRUE"',
                     'style="display: none !important"',
                     'style="VISIBILITY:/**/hidden"'):
            for doc in (INEP.replace('<html>', '<html ' + attr + '>'),
                        INEP.replace('<a href="' + ed.TDI_MUNICIPIO_ZIP,
                                     '<a ' + attr + ' href="' + ed.TDI_MUNICIPIO_ZIP),
                        INEP.replace('<h1>', '<div ' + attr + '><h1>').replace('</h1>', '</h1></div>')):
                with self.subTest(attr=attr), self.assertRaises(ed.CatalogueError):
                    ed.parse_inep_tdi_2025(fixture(ed.INEP_URL, doc))

    def test_hidden_inline_and_same_block_subject(self):
        target = 'repasses financeiros mensais.'
        for replacement in (
            'assunto ausente.</p><aside>' + target + '</aside><p>',
            'assunto ausente.<aside>' + target + '</aside>',
            '<span hidden>' + target + '</span>',
            '<span aria-hidden="true">' + target + '</span>',
            '<span style="visibility: hidden">' + target + '</span>',
            'assunto ausente.</p><p>' + target,
        ):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(
                    ed.CatalogueError, "fnde_subject_mismatch"):
                ed.parse_fnde_catalogue(fixture(ed.FNDE_URL, FNDE.replace(target, replacement)))
        good = FNDE.replace(target, '<span>repasses financeiros</span> mensais.')
        ed.parse_fnde_catalogue(fixture(ed.FNDE_URL, good))
        good = FNDE.replace('<p>', '<li>').replace('</p>', '</li>')
        ed.parse_fnde_catalogue(fixture(ed.FNDE_URL, good))

    def test_declared_charset(self):
        response = fixture(ed.INEP_URL, INEP)
        for mime in ('text/html; charset=iso-8859-1', 'text/html; charset=utf-16',
                     'text/html; charset=utf-8; charset=iso-8859-1',
                     'text/html; charset', 'text/html; charset='):
            with self.subTest(mime=mime), self.assertRaisesRegex(ed.CatalogueError, "charset_mismatch"):
                ed.parse_inep_tdi_2025(replace(response, content_type=mime))
        ed.parse_inep_tdi_2025(replace(response, content_type='text/html'))
        ed.parse_inep_tdi_2025(replace(response, content_type='text/html; Charset="UTF-8"'))
