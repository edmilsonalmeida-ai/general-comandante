"""SUPERLAB — módulo de privacidade e controle de saída.
Usado por deepseek_dual_lab.py e superlab_interactive_l4.py.
Fail-closed: qualquer padrão sensível bloqueia a chamada.
"""
import json

OUTBOUND_BLOCK = (
    "dados_brutos", "cpf:", "paciente:", "lamivudina", "api_key", "token=",
    "c:\\users\\", "/mnt/data/", "senha:", "genótipo pessoal",
    "medical_pdf", "real_genotype", "patient_records"
)

def check_outbound(payload, max_bytes=15000):
    """Verifica tamanho e padrões sensíveis. Levanta ValueError se bloquear."""
    raw = json.dumps(payload, ensure_ascii=False)
    if len(raw.encode("utf-8")) > max_bytes:
        raise ValueError("NO_GO_INPUT_LIMIT")
    lowered = raw.lower()
    for term in OUTBOUND_BLOCK:
        if term in lowered:
            raise ValueError("NO_GO_PERSONAL_DATA")
    return raw.encode("utf-8")

def sanitize_document(value, max_bytes=18000):
    """Alias usado pelo superlab interativo."""
    return check_outbound(value, max_bytes)
