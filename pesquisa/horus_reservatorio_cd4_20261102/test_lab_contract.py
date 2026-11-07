"""SUPERTEST L4 — adversarial, offline, sem materiais clínicos reais."""
import copy
import importlib.util
from pathlib import Path
import unittest
P = Path(__file__).with_name("lab_contract.py")
S = importlib.util.spec_from_file_location("horus_cd4_l4", P)
m = importlib.util.module_from_spec(S)
S.loader.exec_module(m)

def row(study="MAN2025", donor="SYN-D01", cell="SYN-C01",
        infection="unresolved", transcription="abortive", provirus="not_measured"):
    return {"study": study, "donor": donor, "cell": cell, "subtype": "TCM",
            "infection": infection, "transcription": transcription, "provirus": provirus}

class ContractL4(unittest.TestCase):
    def test_01_environment_general_only(self):
        self.assertEqual(m.validate_environment(m.REPOSITORY), "GENERAL_ONLY")
    def test_02_cross_repo_no_go(self):
        with self.assertRaisesRegex(m.Blocked, "CROSS_REPOSITORY"):
            m.validate_environment("foreign/other-project")
    def test_03_valid_synthetic_unresolved(self):
        self.assertEqual(m.validate_rows([row()])[0]["infection"], "unresolved")
    def test_04_real_identifier_refused(self):
        with self.assertRaisesRegex(m.Blocked, "NOT_SYNTHETIC"):
            m.validate_rows([row(donor="PERSON-123")])
    def test_05_extra_sensitive_field_refused(self):
        x = row(); x["cpf"] = "00000000000"
        with self.assertRaisesRegex(m.Blocked, "FIELD_SCHEMA"):
            m.validate_rows([x])
    def test_06_missing_field_refused(self):
        x = row(); x.pop("provirus")
        with self.assertRaisesRegex(m.Blocked, "FIELD_SCHEMA"):
            m.validate_rows([x])
    def test_07_unreviewed_study_refused(self):
        with self.assertRaisesRegex(m.Blocked, "NOT_SYNTHETIC"):
            m.validate_rows([row(study="UNVERIFIED")])
    def test_08_intact_without_proviral_test_refused(self):
        with self.assertRaisesRegex(m.Blocked, "INFERRED_INTACT"):
            m.validate_rows([row(infection="intact_confirmed")])
    def test_09_defective_without_proviral_test_refused(self):
        with self.assertRaisesRegex(m.Blocked, "INFERRED_DEFECTIVE"):
            m.validate_rows([row(infection="defective_confirmed")])
    def test_10_negative_not_cure(self):
        with self.assertRaisesRegex(m.Blocked, "NEGATIVE_ASSAY"):
            m.validate_rows([row(infection="no_evidence_detected")])
    def test_11_silent_intact_is_compatible(self):
        x=row(infection="intact_confirmed", transcription="undetected", provirus="intact")
        self.assertEqual(len(m.validate_rows([x])),1)
    def test_12_no_signal_cannot_set_uninfected_label(self):
        x=row(infection="uninfected",transcription="undetected")
        with self.assertRaisesRegex(m.Blocked,"INVALID_PHENOTYPE"):m.validate_rows([x])
    def test_13_not_assayed_distinct_from_undetected(self):
        x=row(transcription="not_assayed")
        self.assertEqual(m.validate_rows([x])[0]["transcription"],"not_assayed")
    def test_14_duplicate_cell_refused(self):
        with self.assertRaisesRegex(m.Blocked,"DUPLICATED_CELL"):m.validate_rows([row(),copy.deepcopy(row())])
    def test_15_training_same_donor_leakage(self):
        with self.assertRaisesRegex(m.Blocked,"SAME_DONOR_LEAKAGE"):
            m.split_provenance([row()],[row(cell="SYN-C02")])
    def test_16_training_same_cell_leakage(self):
        with self.assertRaisesRegex(m.Blocked,"SAME_CELL_LEAKAGE"):
            m.split_provenance([row()],[row(donor="SYN-D02")])
    def test_17_donor_split_not_external_study(self):
        self.assertEqual(m.split_provenance([row()],[row(donor="SYN-D02",cell="SYN-C02")]),
            "DONOR_HELD_OUT_NOT_EXTERNAL_STUDY")
    def test_18_external_study_heldout(self):
        self.assertEqual(m.split_provenance([row()],[row(study="BUTTA2026",donor="SYN-D02",cell="SYN-C02")]),
            "INDEPENDENT_STUDY_HELD_OUT")
    def test_19_empty_split_refused(self):
        with self.assertRaisesRegex(m.Blocked,"EMPTY_PARTITION"):m.split_provenance([], [row()])
    def test_20_doi_without_fulltext_not_refutation(self):
        self.assertEqual(m.source_gate("10.1371/journal.ppat.1012822",repudiates=True),
            "PENDENTE_VERIFICACAO_PRIMARIA")
    def test_21_original_access_not_enough_to_refute(self):
        self.assertEqual(m.source_gate("10.1371/journal.ppat.1012822",True,True,repudiates=True),
            "PENDENTE_CONTRAPROVA")
    def test_22_counterevidence_still_needs_review(self):
        self.assertEqual(m.source_gate("10.1371/journal.ppat.1012822",True,True,
            counterevidence=["some_reference"],repudiates=True),
            "CONTESTACAO_DOCUMENTADA_AGUARDA_VALIDACAO_INDEPENDENTE")
    def test_23_supplement_missing_labeled(self):
        self.assertEqual(m.source_gate("10.1038/s41586-026-10298-w",True,True),
            "RESULTADO_PRIMARIO_LIDO_SUPLEMENTO_PENDENTE")
    def test_24_unlisted_doi_is_pending(self):
        self.assertEqual(m.source_gate("10.1016/fiction",True,True),
            "PENDENTE_VERIFICACAO_PRIMARIA")
    def test_25_receipt_deterministic_and_no_clinical_go(self):
        a=m.receipt([row()])
        b=m.receipt([row()])
        self.assertEqual(a["dataset_sha256"], b["dataset_sha256"])
        self.assertFalse(a["safe_for_clinical_decisions"])
        self.assertFalse(a["scientific_homologation"])
        self.assertTrue(a["no_cross_project_data"])
    def test_26_receipt_no_patient_genotype(self):
        a=m.receipt([row()])
        self.assertNotIn("cpf",str(a).lower())
        self.assertNotIn("genotype",str(a).lower())
    def test_27_data_is_bounded(self):
        with self.assertRaisesRegex(m.Blocked,"INVALID_DATASET"):m.validate_rows([row()]*1001)
    def test_28_unknown_not_auto_cleared(self):
        self.assertEqual(m.receipt([row()])["labels"],{"unresolved":1})
    def test_29_defective_and_intact_separated(self):
        x=row(infection="defective_confirmed",provirus="defective")
        y=row(donor="SYN-D02",cell="SYN-C02",infection="intact_confirmed",provirus="intact")
        self.assertEqual(m.receipt([x,y])["labels"],
                         {"defective_confirmed":1,"intact_confirmed":1})
    def test_30_cannot_smuggle_real_data_as_extra_text(self):
        x=row();x["donor"]="SYN-paciente-123"
        with self.assertRaisesRegex(m.Blocked,"SENSITIVE_DATA"):m.validate_rows([x])

if __name__ == "__main__":
    unittest.main(verbosity=2)
