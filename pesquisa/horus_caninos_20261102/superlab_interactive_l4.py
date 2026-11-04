#!/usr/bin/env python3
"""HÓRUS SuperLAB L4: duas missões DeepSeek, GPT como parecer científico, interação cruzada.
Sem upload de dados pessoais, sem execução wet lab; dry-run por padrão.
O parecer GPT neste arquivo é autoria GPT nesta sessão, NÃO é nova chamada à API OpenAI.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

from superlab_privacy import sanitize_document  # módulo extraído
try:
    from superlab_receipt import make_receipt, save_receipt
except ImportError:
    make_receipt = save_receipt = None

API = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-pro"
MAX_TOKENS = 6144
SECOND_ATTEMPT_TOKENS = 4096
MAX_BYTES = 18000
MAX_CALLS = 5
MAX_BUDGET_USD = 0.50
PRICE_INPUT_PEAK = 1.32 / 1_000_000
PRICE_OUTPUT_PEAK = 3.96 / 1_000_000
AUTH_VALUE = "AUTORIZO_SOMENTE_PESQUISA_PUBLICA_20261102"
REQUIRED_DATE = "2026-11-02"

SOURCES = [
    {"doi": "10.1073/pnas.2116630118", "domain": "fossil"},
    {"doi": "10.1126/science.1175824", "domain": "fossil"},
    {"doi": "10.1086/202027", "domain": "alternative_development"},
    {"doi": "10.1016/j.cub.2024.11.027", "domain": "modern_genetics"},
    {"doi": "10.1242/dev.117887", "domain": "odontogenesis"},
    {"doi": "10.1371/journal.ppat.1010354", "domain": "hiv_latency"},
    {"doi": "10.1080/22221751.2022.2026198", "domain": "hiv_latency"},
    {"doi": "10.1128/JVI.69.4.2233-2239.1995", "domain": "hiv_entry"},
    {"doi": "10.1186/s13059-023-03019-3", "domain": "primate_gene_regulation"},
]
QUESTION = (
    "Que processos mudaram o fenótipo dos caninos na linhagem humana, como surgiu a "
    "variação hereditária e como ela se manteve em populações? Em eixo independente, "
    "quais vias BMP4/MSX1, FGF4/FGF8, SHH, WNT/β-catenina, EDA/EDAR, PITX2 e HS3ST3A1 "
    "são relevantes à interação HIV-célula? Separar seleção populacional de evasão "
    "imunitária viral e NÃO inferir cura ou ancestralidade comum de mecanismos."
)
GPT_BASIS = (
    "GPT (síntese documental desta conversa; não resposta de API): fósseis de "
    "Ardipithecus mostram redução precoce do dimorfismo dos caninos, mas não existe "
    "variante ancestral causal identificada; estudos de desenvolvimento dentário em "
    "camundongos e GWAS de humanos modernos não demonstram causa da transição. "
    "WNT/β-catenina também participa da regulação da latência do HIV, porém há "
    "resultados heterogêneos; heparan sulfato interage com envelope viral, mas o "
    "efeito específico de HS3ST3A1 na entrada do HIV permanece não demonstrado. "
    "SIVcpz pode causar doença em chimpanzés. Separar herança de genes, "
    "seleção e persistência de um vírus. Não usar dados de pacientes."
)
SYS = (
    "Você é um revisor científico. Responda SOMENTE JSON com chaves "
    "status (ACCEPT/REVISE/REFUSE), claims (lista), objections (lista), "
    "unknowns (lista), sources (lista). Distinguir dado, inferência e hipótese; "
    "NUNCA alegar leitura/verificação de texto integral que não recebeu. "
    "NÃO produzir instruções de laboratório, engenharia viral, dados privados "
    "ou recomendação terapêutica. Português brasileiro. "
    "Além de status, claims, objections, unknowns, sources, incluir paper_disputes (lista). "
    "Ao contrariar diretamente um achado publicado, indicar DOI, kind=DENIAL_OF_PUBLISHED_RESULT, "
    "method_assessment, result_assessment, limitation_assessment e counter_evidence_doi. "
    "Se os métodos/resultados originais não foram fornecidos, classificar PENDENTE_VERIFICACAO_PRIMARIA, "
    "NUNCA afirmar falsidade de resultado apenas pela opinião do modelo. "
    "Distinguir crítica da extrapolação (UNSUPPORTED_EXTRAPOLATION) de negação do artigo. "
    "JSON COMPACTO: no máximo 3 itens curtos em cada lista, até 450 palavras totais, "
    "sem cercas Markdown ou textos anteriores/posteriores ao JSON. "
    "Exemplo de JSON valido: {\"status\":\"REVISE\",\"claims\":[\"hipotese\"],"
    "\"objections\":[\"objecao\"],\"unknowns\":[\"desconhecido\"],\"sources\":[\"DOI\"],\"paper_disputes\":[]}."
)

def compact_review(review):
    return {
        "status": review["status"],
        "claims": review["claims"][:8],
        "objections": review["objections"][:8],
        "unknowns": review["unknowns"][:8],
    }

def task(agent, turn, responses=None, primary_evidence=None):
    responses = responses or {}
    if agent == "A" and turn == 1:
        msg = {
            "mission": "A: evolução, origem de mudança canina, herança e permanência populacional; parecer CEGO à opinião GPT.",
            "question": QUESTION, "references": SOURCES,
            "demand": "Apresente causas alternativas, limites dos fósseis, seleção versus deriva."
        }
    elif agent == "B" and turn == 1:
        msg = {
            "mission": "B: realizar teste de ciência molecular conjuntamente com a hipótese escrita pelo GPT; contestar o GPT.",
            "question": QUESTION, "references": SOURCES,
            "gpt_baseline": GPT_BASIS, "gpt_baseline_type": "STATIC_GPT_SESSION_REVIEW",
            "demand": "Criticar todas as conexões dentição/HIV sem alegar causalidade não demonstrada."
        }
    elif agent == "A" and turn == 2:
        msg = {
            "mission": "A: REBATER o primeiro parecer do agente B; manter foco específico em evolução dentária.",
            "your_prior": compact_review(responses["A1"]),
            "counterparty": compact_review(responses["B1"]),
            "demand": "Responder explicitamente a pelo menos uma objeção de B e apontar divergência restante."
        }
    elif agent == "B" and turn == 2:
        msg = {
            "mission": "B: revisão conjunta GPT+DeepSeek com CONTRADITÓRIO do agente A.",
            "gpt_baseline": GPT_BASIS,
            "your_prior": compact_review(responses["B1"]),
            "counterparty": compact_review(responses["A2"]),
            "demand": "Responder a A, testar coerência com GPT, separar conclusões convergentes de divergentes."
        }
    elif agent == "C" and turn == 3:
        msg = {
            "mission": "C: árbitro adversarial documental; NÃO declarar homologação científica.",
            "gpt_baseline": GPT_BASIS,
            "A_final": compact_review(responses["A2"]),
            "B_final": compact_review(responses["B2"]),
            "demand": "Contrapor resultados e identificar alegações inválidas. REFUSE quando ausente evidência."
        }
    else:
        raise ValueError("NO_GO_UNEXPECTED_TURN")
    if primary_evidence is not None:
        msg["primary_evidence"] = primary_evidence
        msg["primary_evidence_instruction"] = ("Consultar métodos, resultados, controles e limitações "
            "nos excertos disponíveis. Trecho ausente ou suplemento não lido deve ser declarado "
            "PENDENTE_VERIFICACAO_PRIMARIA; não inventar exame integral de artigo.")
    return msg

def payload(agent, turn, responses=None, primary_evidence=None):
    msg = task(agent, turn, responses, primary_evidence)
    sanitize_document(msg, max_bytes=MAX_BYTES)
    return {
        "model": MODEL, "max_tokens": MAX_TOKENS,
        "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"}, "stream": False,
        "messages": [
            {"role": "system", "content": SYS},
            {"role": "user", "content": json.dumps(msg, ensure_ascii=False)}
        ],
    }

def estimated_cost(body):
    # Conservador: tamanho UTF-8 em bytes como limite superior para tokens de entrada
    # Reserva pior caso de duas tentativas controladas, incluindo tokens de reasoning.
    return 2 * len(sanitize_document(body, max_bytes=MAX_BYTES).encode("utf-8")) * PRICE_INPUT_PEAK + (MAX_TOKENS + SECOND_ATTEMPT_TOKENS) * PRICE_OUTPUT_PEAK

def validate_reply(data):
    if not isinstance(data, dict) or data.get("status") not in ("ACCEPT", "REVISE", "REFUSE"):
        raise ValueError("NO_GO_SCHEMA")
    for key in ("claims", "objections", "unknowns", "sources"):
        if not isinstance(data.get(key), list) or any(not isinstance(x, str) for x in data[key]):
            raise ValueError("NO_GO_SCHEMA")
    if not data["objections"] or not data["unknowns"]:
        raise ValueError("NO_GO_MISSING_CRITIQUE")
    if not isinstance(data.get("paper_disputes"), list):
        raise ValueError("NO_GO_BAD_PAPER_DISPUTES")
    sanitize_document(data, max_bytes=MAX_BYTES)
    return data

def invoke(body, key, client=None):
    """Retoma o cliente comprovado em 31/10: V4-Pro high e fallback low.
    Não repetir após JSON válido; máximo duas tentativas por turno.
    """
    raw = sanitize_document(body, max_bytes=MAX_BYTES).encode("utf-8")
    total_tokens = 0
    for attempt, (effort, token_budget) in enumerate(
        (("high", MAX_TOKENS), ("low", SECOND_ATTEMPT_TOKENS)), start=1
    ):
        if client is not None and attempt > 1:
            break
        if client is not None:
            reply = client(body)
        else:
            request_body = dict(body)
            request_body.pop("thinking", None)
            request_body["reasoning_effort"] = effort
            request_body["max_tokens"] = token_budget
            data = sanitize_document(request_body, max_bytes=MAX_BYTES).encode("utf-8")
            request = urllib.request.Request(
                API, data=data, method="POST", headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + key,
                }
            )
            with urllib.request.urlopen(request, timeout=120) as stream:
                response_bytes = stream.read(200000)
            try:
                reply = json.loads(response_bytes)
            except (json.JSONDecodeError, UnicodeDecodeError):
                print("HORUS_JSON_HTTP_INVALID attempt="+str(attempt)+
                      " sha256="+hashlib.sha256(response_bytes).hexdigest()[:16])
                if attempt == 2:
                    raise ValueError("NO_GO_HTTP_NON_JSON")
                continue
        try:
            item = reply["choices"][0]
            content = item.get("message", {}).get("content") or ""
            reason = item.get("finish_reason", "UNSPECIFIED")
            usage = reply.get("usage", {})
            total_tokens += int(usage.get("total_tokens", 0) or 0)
            print("HORUS_DEEPSEEK_ATTEMPT attempt="+str(attempt)+
                  " model="+str(reply.get("model", "unknown"))+
                  " effort="+effort+" finish="+str(reason)+
                  " chars="+str(len(content))+
                  " tokens="+str(usage.get("total_tokens", "unknown"))+
                  " sha256="+hashlib.sha256(content.encode()).hexdigest()[:16])
            doc = validate_reply(json.loads(content))
            return {"review": doc, "model": reply.get("model", "UNSPECIFIED"),
                    "usage": {"total_tokens": total_tokens, "last_request": usage},
                    "sha256": hashlib.sha256(content.encode()).hexdigest(),
                    "attempts": attempt}
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as err:
            print("HORUS_STRUCTURED_RETRY attempt="+str(attempt)+
                  " cause="+type(err).__name__)
            if attempt == 2:
                raise ValueError("NO_GO_STRUCTURED_REPLY_AFTER_TWO_ATTEMPTS")
    raise ValueError("NO_GO_STRUCTURED_REPLY")

def plan(third=False):
    fake = {"status": "REVISE", "claims": ["hipótese"], "objections": ["contraprova"],
            "unknowns": ["mecanismo"], "sources": []}
    stages = [("A", 1), ("B", 1), ("A", 2), ("B", 2)] + ([("C", 3)] if third else [])
    example = {"A1": fake, "B1": fake, "A2": fake, "B2": fake}
    limit = sum(estimated_cost(payload(a, t, example)) for a, t in stages)
    if len(stages) > MAX_CALLS or limit > MAX_BUDGET_USD:
        raise ValueError("NO_GO_BUDGET")
    return stages, limit

def run(third=False, key=None, client=None, primary_evidence=None):
    stages, limit = plan(third)
    outputs, short = [], {}
    spent_reservation = 0
    for agent, turn in stages:
        body = payload(agent, turn, short, primary_evidence)
        reservation = estimated_cost(body)
        if spent_reservation + reservation > MAX_BUDGET_USD:
            raise ValueError("NO_GO_BUDGET")
        spent_reservation += reservation
        answer = invoke(body, key or "", client)
        print("HORUS_AGENT_API_PASS role="+agent+str(turn)+" tokens="+str(answer["usage"].get("total_tokens","unknown")))
        short[agent + str(turn)] = answer["review"]
        outputs.append({
            "primary_study_review_status": "PENDENTE_AUDITORIA_INDEPENDENTE",
            "agent": agent, "turn": turn, "model": answer["model"],
            "response_sha256": answer["sha256"],
            "usage": answer["usage"], "review": answer["review"]
        })
    if [x["agent"] for x in outputs[:4]] != ["A", "B", "A", "B"]:
        raise ValueError("NO_GO_NO_INTERACTION")
    return {
        "status": "INTERACTION_COMPLETED_NOT_SCIENTIFIC_HOMOLOGATION",
        "gpt_participation": "GPT_SESSION_BASELINE_ONLY_NO_NEW_OPENAI_API_CALL",
        "gpt_basis_sha256": hashlib.sha256(GPT_BASIS.encode()).hexdigest(),
        "deepseek_paid_calls": len(stages),
        "estimated_upper_bound_usd": round(spent_reservation, 5),
        "personal_data": False,
        "rounds": outputs,
        "primary_source_access_in_prompt": bool(primary_evidence),
        "scientific_homologation": False,
    }

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true")
    p.add_argument("--third", action="store_true")
    p.add_argument("--receipt", action="store_true", help="Gerar recibo unificado no dry-run")
    p.add_argument("--out", default="horus_superlab_public_reviews.json")
    p.add_argument("--primary", help="Pacote primário Europe PMC gerado no mesmo SUPERLAB")
    args = p.parse_args()
    stages, limit = plan(args.third)
    if not args.execute:
        result = {"status":"DRY_RUN_INTERACTION_PASS",
            "stages":[f"{a}{t}" for a,t in stages], "estimated_upper_bound_usd":round(limit,5),
            "paid_calls":0, "gpt_baseline_only":True}
        print(json.dumps(result, ensure_ascii=False))
        if args.receipt and make_receipt:
            r = make_receipt(run_type="DRY_RUN_INTERACTION", branch="lab/horus-caninos-supertest-l4-20261102",
                             sha="dry-run", tests_passed=0, paid_calls=0, estimated_usd=limit)
            save_receipt(r, "recibo_dry_run_interactive.json")
            print("HORUS_RECEIPT_SAVED")
        return 0
    if os.getenv("HORUS_RESEARCH_AUTHORIZATION") != AUTH_VALUE:
        raise ValueError("NO_GO_AUTHORIZATION")
    if os.getenv("DEEPSEEK_PRICE_REVALIDATED") != REQUIRED_DATE:
        raise ValueError("NO_GO_PRICE_REVALIDATION")
    if os.getenv("GITHUB_REPOSITORY") not in ("", "edmilsonalmeida-ai/general-comandante", None):
        raise ValueError("NO_GO_WRONG_REPO")
    key = os.getenv("GENERAL_DEEPSEEK_API_KEY", "")
    if not key:
        raise ValueError("NO_GO_NO_DEEPSEEK_KEY")
    if not args.primary:
        raise ValueError("NO_GO_PRIMARY_ARTICLES_NOT_RETRIEVED")
    packet = json.loads(Path(args.primary).read_text(encoding="utf-8"))
    if packet.get("repo_isolation") != "GENERAL_HORUS_ONLY" or packet.get("verified_fulltext_count", 0) < 1:
        raise ValueError("NO_GO_PRIMARY_ACCESS_UNVERIFIED")
    primary_evidence = [{k: v for k, v in item.items() if k in (
        "doi", "pmcid", "url", "methods_excerpt", "results_excerpt",
        "source_access", "supplement_reviewed")} for item in packet["sources"]]
    result = run(args.third, key=key, primary_evidence=primary_evidence)
    import importlib.util
    gate_path = Path(__file__).with_name("primary_evidence_gate.py")
    spec = importlib.util.spec_from_file_location("horus_primary_gate", gate_path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    result["primary_source_gates"] = [gate.annotate_agent_review(x["review"], packet)
                                       for x in result["rounds"]]
    result["publication_result_rejections_validated"] = False
    # Official response is a public-literature discussion; never include real patient data.
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("HORUS_SUPERLAB_INTERACTION_COMPLETE deepseek_calls="+str(result["deepseek_paid_calls"]))
    print("SCIENCE_HOMOLOGATION=false")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        # Fail closed; do not echo server responses or private credentials
        print("HORUS_SUPERLAB_NO_GO", type(e).__name__)
        sys.exit(3)
