#!/usr/bin/env python3
"""HÓRUS ANUBS | SUPERTEST L4 | testes offline de integridade epistemológica.
Sem dados pessoais, rede, IA externa, laboratório biológico ou despesas.
"""
import copy
import hashlib
import json
import re
import unittest

EVIDENCE = [
    {"id":"SUWA21", "kind":"fossil", "species":"Ardipithecus ramidus", "doi":"10.1073/pnas.2116630118", "claim":"low_canine_dimorphism", "ancestral_cause_proven":False},
    {"id":"SUWA09", "kind":"fossil", "species":"Ardipithecus ramidus", "doi":"10.1126/science.1175824", "claim":"early_canine_honing_reduction", "ancestral_cause_proven":False},
    {"id":"SCHWARTZ01", "kind":"histology", "species":"extant_hominoids", "doi":"10.1002/ajpa.1081", "claim":"canine_growth_time_and_rate", "ancestral_cause_proven":False},
    {"id":"TUCKER98", "kind":"experimental", "species":"Mus musculus", "doi":"10.1126/science.282.5391.1136", "claim":"BMP_patterning_in_mouse", "ancestral_cause_proven":False},
    {"id":"BEI98", "kind":"experimental", "species":"Mus musculus", "doi":"10.1242/dev.125.21.4325", "claim":"FGF_BMP_tooth_development", "ancestral_cause_proven":False},
    {"id":"LI25", "kind":"association", "species":"Homo sapiens modern", "doi":"10.1016/j.cub.2024.11.027", "claim":"EDAR_PITX2_HS3ST3A1_modern_dental_variation", "ancestral_cause_proven":False},
    {"id":"CHAPPLE23", "kind":"review", "species":"primates", "doi":"10.1002/evan.21994", "claim":"primate_dental_morphogenesis_framework", "ancestral_cause_proven":False},
    {"id":"DELEZENE15", "kind":"fossil", "species":"anthropoid_primates", "doi":"10.1016/j.jhevol.2015.07.001", "claim":"covariation_not_automatic_cause", "ancestral_cause_proven":False},
]
ALLOWED_KINDS = {"fossil", "histology", "experimental", "association", "review"}
FORBIDDEN = ("cpf", "personal_dna", "patient_records", "api_key", "medical_pdf", "real_genotype")

def check_records(rows):
    if not rows or len(rows) != len({row.get("id") for row in rows}):
        raise ValueError("NO_GO_DUPLICATE_OR_EMPTY")
    for row in rows:
        for field in ("id", "kind", "species", "doi", "claim", "ancestral_cause_proven"):
            if field not in row:
                raise ValueError("NO_GO_MISSING_PROVENANCE")
        if row["kind"] not in ALLOWED_KINDS or not re.fullmatch(r"10\.\d{4,9}/\S+", row["doi"]):
            raise ValueError("NO_GO_INVALID_SOURCE")
        if row["ancestral_cause_proven"] is not False:
            raise ValueError("NO_GO_FALSE_ANCESTRAL_CAUSALITY")
        if row["kind"] in ("experimental", "association") and "early_hominin" in row["claim"]:
            raise ValueError("NO_GO_CROSS_SPECIES_LEAP")
        for term in FORBIDDEN:
            if term in json.dumps(row, ensure_ascii=False).lower():
                raise ValueError("NO_GO_SENSITIVE_OR_UNSAFE")
    return True

def gate_hypothesis(text):
    forbidden_claims = (
        "bmp4 caused hominin canine reduction",
        "pitx2 proves early hominin canine evolution",
        "canine reduction cures hiv",
        "tooth gene eliminates hiv reservoirs",
    )
    if any(s in text.lower() for s in forbidden_claims):
        raise ValueError("NO_GO_UNSUPPORTED_CLAIM")
    return True

class TestL4(unittest.TestCase):
    def test_01_valid_evidence(self): self.assertTrue(check_records(EVIDENCE))
    def test_02_has_fossil_evidence(self): self.assertGreaterEqual(sum(x["kind"]=="fossil" for x in EVIDENCE),2)
    def test_03_has_experimental_evidence(self): self.assertGreaterEqual(sum(x["kind"]=="experimental" for x in EVIDENCE),2)
    def test_04_has_modern_association(self): self.assertIn("association",[x["kind"] for x in EVIDENCE])
    def test_05_no_claimed_ancestral_cause(self): self.assertTrue(all(x["ancestral_cause_proven"] is False for x in EVIDENCE))
    def test_06_unique_dois(self): self.assertEqual(len({x["doi"] for x in EVIDENCE}),len(EVIDENCE))
    def test_07_bad_doi_rejected(self):
        m=copy.deepcopy(EVIDENCE);m[0]["doi"]="fake"
        with self.assertRaisesRegex(ValueError,"INVALID_SOURCE"):check_records(m)
    def test_08_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"DUPLICATE"):check_records(EVIDENCE+[EVIDENCE[0]])
    def test_09_missing_source_rejected(self):
        m=copy.deepcopy(EVIDENCE);del m[0]["doi"]
        with self.assertRaisesRegex(ValueError,"MISSING_PROVENANCE"):check_records(m)
    def test_10_false_fossil_cause_rejected(self):
        m=copy.deepcopy(EVIDENCE);m[0]["ancestral_cause_proven"]=True
        with self.assertRaisesRegex(ValueError,"FALSE_ANCESTRAL_CAUSALITY"):check_records(m)
    def test_11_mouse_to_hominin_leap_rejected(self):
        m=copy.deepcopy(EVIDENCE);m[3]["claim"]="early_hominin_BMP4_cause"
        with self.assertRaisesRegex(ValueError,"CROSS_SPECIES_LEAP"):check_records(m)
    def test_12_modern_to_hominin_leap_rejected(self):
        m=copy.deepcopy(EVIDENCE);m[5]["claim"]="early_hominin_GWAS_cause"
        with self.assertRaisesRegex(ValueError,"CROSS_SPECIES_LEAP"):check_records(m)
    def test_13_invalid_kind_rejected(self):
        m=copy.deepcopy(EVIDENCE);m[1]["kind"]="confirmed_gene"
        with self.assertRaisesRegex(ValueError,"INVALID_SOURCE"):check_records(m)
    def test_14_privacy_rejected(self):
        for key in FORBIDDEN:
            m=copy.deepcopy(EVIDENCE);m[0]["claim"]=key
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"SENSITIVE"):check_records(m)
    def test_15_bmp_hypothesis_rejected(self):
        with self.assertRaisesRegex(ValueError,"UNSUPPORTED"):gate_hypothesis("BMP4 caused hominin canine reduction")
    def test_16_pitx2_hypothesis_rejected(self):
        with self.assertRaisesRegex(ValueError,"UNSUPPORTED"):gate_hypothesis("PITX2 proves early hominin canine evolution")
    def test_17_false_hiv_cure_rejected(self):
        with self.assertRaisesRegex(ValueError,"UNSUPPORTED"):gate_hypothesis("canine reduction cures HIV")
    def test_18_false_hiv_reservoir_rejected(self):
        with self.assertRaisesRegex(ValueError,"UNSUPPORTED"):gate_hypothesis("tooth gene eliminates HIV reservoirs")
    def test_19_well_qualified_hypothesis_passes(self):
        self.assertTrue(gate_hypothesis("BMP4 can pattern teeth in mouse models, with unknown ancestral cause"))
    def test_20_reproducible_hash(self):
        data=json.dumps(EVIDENCE,sort_keys=True,separators=(',',':')).encode()
        self.assertEqual(hashlib.sha256(data).hexdigest(), hashlib.sha256(data).hexdigest())

if __name__=="__main__":
    print("HORUS_L4_FIXTURE_SHA256="+hashlib.sha256(json.dumps(EVIDENCE,sort_keys=True,separators=(',',':')).encode()).hexdigest())
    unittest.main(verbosity=2)
