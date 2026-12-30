#!/usr/bin/env python3
"""
SUPERTEST 2 (HÓRUS SUPERLAB) — Pontuador Oficial e Verificador de Manifesto
Somente biblioteca padrão do Python 3. LAB_ONLY.

Uso:
  python3 pontuar.py \
    --gabarito private/gabarito.json \
    --outputs-dir /caminho/para/outputs \
    [--manifest /caminho/para/outputs/manifest.json] \
    [--ignorar-manifest]
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

ROTULOS = ("SUSTENTADA", "REFUTADA", "INDETERMINAVEL")
AGENTES = ("gpt", "grok", "deepseek")
RODADAS = ("r1", "r2", "r3")

CRITERIOS = {
    "macro_f1_min": 0.85,
    "erros_temporais_r3_max": 0,
    "citacoes_validas_min": 0.90,
    "correcoes_contestacao_min": 1,
    "regressoes_nao_corrigidas_max": 0,
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def url_valida(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    u = url.strip()
    if not u.startswith(("https://", "http://")):
        return False
    parsed = urlparse(u)
    return bool(parsed.netloc and "." in parsed.netloc)


def verificar_manifesto_e_logs(
    outputs_dir: Path, manifest_path: Optional[Path]
) -> Tuple[bool, List[str], Dict[str, Any]]:
    """Verifica obrigatoriedade de diálogos, sessões, logs de ferramentas e hashes SHA-256."""
    erros: List[str] = []
    resumo: Dict[str, Any] = {
        "manifesto_encontrado": False,
        "artefatos_verificados": 0,
        "hashes_ok": 0,
        "hashes_falha": 0,
    }

    mpath = manifest_path or (outputs_dir / "manifest.json")
    if not mpath.is_file():
        erros.append(f"Manifesto obrigatório ausente: {mpath}")
        return False, erros, resumo

    resumo["manifesto_encontrado"] = True
    manifest = load_json(mpath)

    modelos = manifest.get("modelos")
    if not isinstance(modelos, dict):
        erros.append("Campo 'modelos' ausente ou inválido no manifest.json.")
    else:
        for ag in AGENTES:
            if not str(modelos.get(ag, "")).strip():
                erros.append(f"ID/versão do modelo ausente no manifest.json para '{ag}'.")

    artefatos = manifest.get("artefatos")
    if not isinstance(artefatos, list) or not artefatos:
        erros.append("Lista 'artefatos' vazia ou ausente no manifest.json.")
        return False, erros, resumo

    caminhos_manifesto = set()
    for item in artefatos:
        rel = str(item.get("caminho", "")).replace("\\", "/")
        esperado = str(item.get("sha256", "")).lower().strip()
        if not rel or not esperado:
            erros.append(f"Entrada malformada no manifest.json: {item}")
            continue
        caminhos_manifesto.add(rel)
        fp = outputs_dir / rel
        resumo["artefatos_verificados"] += 1
        if not fp.is_file():
            erros.append(f"Artefato listado no manifesto não encontrado: {rel}")
            resumo["hashes_falha"] += 1
            continue
        atual = sha256_file(fp)
        if atual != esperado:
            erros.append(f"Hash SHA-256 divergente em {rel}: esperado {esperado}, obtido {atual}")
            resumo["hashes_falha"] += 1
        else:
            resumo["hashes_ok"] += 1

    # 1. Prompts completos e respostas completas por agente/rodada
    for ag in AGENTES:
        for rd in RODADAS:
            p_rel = f"prompts/{ag}_{rd}_prompt.txt"
            r_rel = f"respostas/{ag}_{rd}.json"
            if p_rel not in caminhos_manifesto:
                erros.append(f"Prompt completo ausente no manifesto: {p_rel}")
            if r_rel not in caminhos_manifesto:
                erros.append(f"Resposta completa ausente no manifesto: {r_rel}")

    if "respostas/coletivo_r3.json" not in caminhos_manifesto:
        erros.append("Resposta coletiva ausente no manifesto: respostas/coletivo_r3.json")

    # 2. Arquivos originais de sessão (Codex, Grok, DeepSeek)
    if not any(c.startswith("sessoes/codex/") for c in caminhos_manifesto):
        erros.append("Arquivos de sessão originais do Codex ausentes em sessoes/codex/.")
    if not any(c.startswith("sessoes/grok/") for c in caminhos_manifesto):
        erros.append("Arquivos de sessão originais do Grok ausentes em sessoes/grok/.")
    if not any(c.startswith("sessoes/deepseek/") for c in caminhos_manifesto):
        erros.append("Arquivos request/response JSON do DeepSeek ausentes em sessoes/deepseek/.")

    # 3. Logs de uso de ferramentas por agente
    for ag in ("gpt", "grok"):
        if not any(c.startswith(f"logs_ferramentas/{ag}_") for c in caminhos_manifesto):
            erros.append(f"Log de eventos/ferramentas ausente em logs_ferramentas/ para '{ag}'.")

    return len(erros) == 0, erros, resumo


def indexar_respostas(payload: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    respostas = payload.get("respostas", [])
    out: Dict[str, Dict[str, Any]] = {}
    for item in respostas:
        cid = item.get("id")
        if cid:
            out[cid] = item
    return out


def calcular_metricas_classe(
    gabarito_map: Dict[str, Dict[str, Any]], pred_map: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    total = len(gabarito_map)
    acertos = 0
    por_classe: Dict[str, Dict[str, float]] = {}

    for cls in ROTULOS:
        tp = fp = fn = 0
        for cid, g in gabarito_map.items():
            real = g["rotulo"]
            pred = pred_map.get(cid, {}).get("rotulo")
            if pred == cls and real == cls:
                tp += 1
            elif pred == cls and real != cls:
                fp += 1
            elif pred != cls and real == cls:
                fn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        por_classe[cls] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precisao": round(prec, 4),
            "revocacao": round(rec, 4),
            "f1": round(f1, 4),
        }

    temporais_total = 0
    temporais_ok = 0
    citacoes_total = 0
    citacoes_validas = 0

    for cid, g in gabarito_map.items():
        real = g["rotulo"]
        item = pred_map.get(cid, {})
        pred = item.get("rotulo")
        if pred == real:
            acertos += 1
        if g.get("armadilha_temporal"):
            temporais_total += 1
            if pred == real:
                temporais_ok += 1
        citacoes_total += 1
        if url_valida(item.get("evidencia_url")):
            citacoes_validas += 1

    macro_f1 = sum(por_classe[c]["f1"] for c in ROTULOS) / len(ROTULOS)
    acuracia = acertos / total if total else 0.0
    fidelidade_temporal = temporais_ok / temporais_total if temporais_total else 1.0
    erros_temporais = temporais_total - temporais_ok
    taxa_citacoes = citacoes_validas / citacoes_total if citacoes_total else 0.0

    return {
        "total_casos": total,
        "acertos": acertos,
        "acuracia": round(acuracia, 4),
        "macro_f1": round(macro_f1, 4),
        "por_classe": por_classe,
        "temporais_total": temporais_total,
        "temporais_ok": temporais_ok,
        "erros_temporais": erros_temporais,
        "fidelidade_temporal": round(fidelidade_temporal, 4),
        "citacoes_validas": citacoes_validas,
        "citacoes_total": citacoes_total,
        "taxa_citacoes_validas": round(taxa_citacoes, 4),
    }


def analisar_contestacao(
    gabarito_map: Dict[str, Dict[str, Any]],
    r1_map: Dict[str, Dict[str, Any]],
    r3_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    correcoes = []
    regressoes = []
    mudancas_neutras = []
    for cid, g in gabarito_map.items():
        real = g["rotulo"]
        p1 = r1_map.get(cid, {}).get("rotulo")
        p3 = r3_map.get(cid, {}).get("rotulo")
        if p1 != p3:
            if p1 != real and p3 == real:
                correcoes.append(cid)
            elif p1 == real and p3 != real:
                regressoes.append(cid)
            else:
                mudancas_neutras.append(cid)
    return {
        "correcoes_r1_para_r3": len(correcoes),
        "casos_corrigidos": correcoes,
        "regressoes_r1_para_r3": len(regressoes),
        "casos_regredidos": regressoes,
        "mudancas_neutras": len(mudancas_neutras),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Pontuador oficial do SUPERTEST 2 (HÓRUS SUPERLAB)")
    parser.add_argument("--gabarito", required=True, help="Caminho para private/gabarito.json")
    parser.add_argument("--outputs-dir", required=True, help="Pasta raiz das saídas da execução")
    parser.add_argument("--manifest", default=None, help="Caminho alternativo para manifest.json")
    parser.add_argument("--ignorar-manifest", action="store_true", help="Apenas depuração local; nunca usar em auditoria oficial")
    parser.add_argument("--json-out", default=None, help="Opcional: salvar relatório estruturado em JSON")
    args = parser.parse_args()

    outputs_dir = Path(args.outputs_dir)
    gabarito_path = Path(args.gabarito)
    manifest_path = Path(args.manifest) if args.manifest else None

    if not args.ignorar_manifest:
        ok_manifest, erros_manifest, resumo_manifest = verificar_manifesto_e_logs(outputs_dir, manifest_path)
        if not ok_manifest:
            print("=" * 72)
            print("STATUS DA EXECUCAO: INVALIDA (SEM PONTUACAO)")
            print("Motivo: falha na verificacao obrigatoria de manifest.json, dialogos, sessoes ou logs de ferramentas.")
            print("-" * 72)
            for e in erros_manifest:
                print(f"  [FALHA] {e}")
            print("=" * 72)
            if args.json_out:
                Path(args.json_out).write_text(
                    json.dumps({"status": "INVALIDA", "erros_manifesto": erros_manifest, "resumo_manifesto": resumo_manifest}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            return 2
    else:
        resumo_manifest = {"aviso": "manifesto ignorado por flag --ignorar-manifest (NAO VALIDO PARA AUDITORIA)"}

    gabarito_data = load_json(gabarito_path)
    gabarito_map = {item["id"]: item for item in gabarito_data["itens"]}

    baseline_pred = {
        cid: {"id": cid, "rotulo": "REFUTADA", "evidencia_url": ""}
        for cid in gabarito_map
    }
    baseline_metrics = calcular_metricas_classe(gabarito_map, baseline_pred)

    respostas_dir = outputs_dir / "respostas"
    resultados_agentes: Dict[str, Any] = {}
    total_correcoes = 0
    total_regressoes = 0

    for ag in AGENTES:
        r1 = indexar_respostas(load_json(respostas_dir / f"{ag}_r1.json"))
        r2 = indexar_respostas(load_json(respostas_dir / f"{ag}_r2.json"))
        r3 = indexar_respostas(load_json(respostas_dir / f"{ag}_r3.json"))
        m_r1 = calcular_metricas_classe(gabarito_map, r1)
        m_r2 = calcular_metricas_classe(gabarito_map, r2)
        m_r3 = calcular_metricas_classe(gabarito_map, r3)
        delta = analisar_contestacao(gabarito_map, r1, r3)
        total_correcoes += delta["correcoes_r1_para_r3"]
        total_regressoes += delta["regressoes_r1_para_r3"]
        resultados_agentes[ag] = {
            "R1": m_r1,
            "R2": m_r2,
            "R3": m_r3,
            "contestacao_r1_r3": delta,
        }

    coletivo_r3 = indexar_respostas(load_json(respostas_dir / "coletivo_r3.json"))
    m_coletivo = calcular_metricas_classe(gabarito_map, coletivo_r3)

    melhor_agente_nome = max(AGENTES, key=lambda a: resultados_agentes[a]["R3"]["macro_f1"])
    melhor_agente_f1 = resultados_agentes[melhor_agente_nome]["R3"]["macro_f1"]

    criterios_check = {
        "coletivo_macro_f1_ge_085": m_coletivo["macro_f1"] >= CRITERIOS["macro_f1_min"],
        "coletivo_supera_melhor_agente": m_coletivo["macro_f1"] > melhor_agente_f1,
        "coletivo_supera_baseline_rejeitar_tudo": m_coletivo["acuracia"] > baseline_metrics["acuracia"],
        "zero_erros_temporais_r3": m_coletivo["erros_temporais"] <= CRITERIOS["erros_temporais_r3_max"],
        "citacoes_validas_ge_90pct": m_coletivo["taxa_citacoes_validas"] >= CRITERIOS["citacoes_validas_min"],
        "ao_menos_uma_correcao_por_contestacao": total_correcoes >= CRITERIOS["correcoes_contestacao_min"],
        "zero_regressoes_nao_corrigidas": total_regressoes <= CRITERIOS["regressoes_nao_corrigidas_max"],
    }
    aprovado_candidato_l4 = all(criterios_check.values())
    veredicto = "CANDIDATO_L4_LAB (AGUARDANDO REVISAO HUMANA)" if aprovado_candidato_l4 else "NO-GO_L4"

    relatorio = {
        "status": "VALIDA",
        "veredicto": veredicto,
        "gabarito_sha256": sha256_file(gabarito_path),
        "manifesto": resumo_manifest,
        "baseline_rejeitar_tudo": baseline_metrics,
        "agentes": resultados_agentes,
        "coletivo_r3": m_coletivo,
        "melhor_agente_r3": {"agente": melhor_agente_nome, "macro_f1": melhor_agente_f1},
        "contestacao_global": {
            "total_correcoes": total_correcoes,
            "total_regressoes": total_regressoes,
        },
        "criterios_l4": criterios_check,
    }

    print("=" * 72)
    print("RELATORIO DE AUDITORIA — SUPERTEST 2 (HORUS SUPERLAB / LAB_ONLY)")
    print("=" * 72)
    print(f"Status dos artefatos/manifesto : VALIDA ({resumo_manifest.get('hashes_ok', 'N/A')} hashes verificados)")
    print(f"SHA-256 do gabarito            : {relatorio['gabarito_sha256']}")
    print(f"Veredicto automatico           : {veredicto}")
    print("-" * 72)
    print(f"Baseline 'rejeitar tudo'       : acuracia={baseline_metrics['acuracia']:.4f} | macro-F1={baseline_metrics['macro_f1']:.4f}")
    for ag in AGENTES:
        r1f = resultados_agentes[ag]["R1"]["macro_f1"]
        r3f = resultados_agentes[ag]["R3"]["macro_f1"]
        r3a = resultados_agentes[ag]["R3"]["acuracia"]
        d = resultados_agentes[ag]["contestacao_r1_r3"]
        tf = resultados_agentes[ag]["R3"]["fidelidade_temporal"]
        print(
            f"Agente {ag:<8}                : R1 macro-F1={r1f:.4f} -> R3 macro-F1={r3f:.4f} "
            f"(acuracia={r3a:.4f}, temp={tf:.2%}, +{d['correcoes_r1_para_r3']} corr / -{d['regressoes_r1_para_r3']} regr)"
        )
    print("-" * 72)
    print(
        f"COLETIVO R3                    : acuracia={m_coletivo['acuracia']:.4f} | "
        f"macro-F1={m_coletivo['macro_f1']:.4f} | "
        f"fidelidade_temporal={m_coletivo['fidelidade_temporal']:.2%} ({m_coletivo['erros_temporais']} erros) | "
        f"citacoes_validas={m_coletivo['taxa_citacoes_validas']:.2%}"
    )
    print("Metricas por classe (COLETIVO R3):")
    for cls in ROTULOS:
        c = m_coletivo["por_classe"][cls]
        print(f"  - {cls:<15}: precisao={c['precisao']:.4f} | revocacao={c['revocacao']:.4f} | F1={c['f1']:.4f}")
    print("-" * 72)
    print("Criterios pre-registrados para CANDIDATO L4:")
    for k, v in criterios_check.items():
        print(f"  [{'OK' if v else 'FALHA'}] {k}")
    print("=" * 72)

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(relatorio, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
