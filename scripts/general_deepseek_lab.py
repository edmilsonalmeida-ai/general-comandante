"""GENERAL-ENG-001: independent synthetic follow-up, manually started on Windows.

No input documents; one fixed synthetic POST (once), or non-paid --preflight.
The existing GENERAL Windows DPAPI credential never leaves the process except
to DeepSeek's official host as normal API authentication. No automatic retries.
"""
import argparse
from contextlib import closing, contextmanager
import ctypes
from ctypes import wintypes
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

CAP = 2_000_000
CUTOFF = datetime.fromisoformat("2026-12-09T12:53:22+00:00")
RATES_UNTIL = date(2026, 12, 16)
INPUT_LIMIT, OUTPUT_LIMIT = 1_048_576, 128
MISSION = "GENERAL-ENG-001:manual-deepseek-codex25c1:v1"
ID = re.compile(r"[a-zA-Z0-9_.:-]{1,200}\Z")
BASE = "https://api.deepseek.com"
PAYLOAD = {
    "model": "deepseek-flash",
    "max_tokens": OUTPUT_LIMIT,
    "thinking": {"type": "disabled"},
    "response_format": {"type": "json_object"},
    "messages": [
        {"role": "system", "content": "Teste de laboratório. Use só dados fictícios. "
         "Não use ferramentas, não cite fatos externos, responda em JSON."},
        {"role": "user", "content": "O Codex respondeu 42 para 19+23. "
         "Confira o resultado e escreva uma pergunta curta que teste a conclusão. "
         "Use apenas as chaves resultado (inteiro) e pergunta (texto)."},
    ],
}
BODY = json.dumps(PAYLOAD, ensure_ascii=True).encode()
DIGEST = sha256(BODY).hexdigest()


class Stop(RuntimeError):
    pass


def charge(inp, out):
    if type(inp) is not int or type(out) is not int or not 1 <= inp <= INPUT_LIMIT or not 1 <= out <= OUTPUT_LIMIT:
        raise Stop("uso_nao_validado")
    return (3 * inp + 12 * out + 9) // 10


RESERVE = charge(INPUT_LIMIT, OUTPUT_LIMIT)


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protected_key(path):
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= 4096:
        raise Stop("credencial_local_indisponivel")
    buf = path.read_bytes()
    raw = ctypes.create_string_buffer(buf)
    source, output = Blob(len(buf), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte))), Blob()
    api = ctypes.windll.crypt32.CryptUnprotectData
    api.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    api.restype = wintypes.BOOL
    if not api(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise Stop("credencial_nao_disponivel_nesta_conta_windows")
    try:
        key = ctypes.string_at(output.data, output.size).decode("ascii").strip()
    finally:
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            fn = ctypes.windll.kernel32.LocalFree
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = ctypes.c_void_p
            fn(output.data)
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{8,180}", key):
        raise Stop("formato_da_credencial_nao_validado")
    return key


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(path, key, body=None):
    if path not in {"/user/balance", "/chat/completions"}:
        raise Stop("destino_nao_autorizado")
    req = Request(BASE + path, headers={"Authorization": "Bearer " + key,
                                         "Content-Type": "application/json"},
                  data=body, method="GET" if body is None else "POST")
    with build_opener(NoRedirect()).open(req, timeout=45) as f:
        data = f.read(131073)
    if len(data) > 131072:
        raise Stop("resposta_maior_que_o_limite")
    return json.loads(data)


@contextmanager
def gateway_lock(root):
    import msvcrt
    # Same lock used by the installed General gateway; never race its reservations.
    with (root / "resources.lock").open("a+b") as f:
        if not f.tell():
            f.write(b"0")
            f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def limited_text(path, maximum):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > maximum:
        raise Stop("arquivo_de_contabilidade_nao_verificado")
    return path.read_text(encoding="utf-8-sig")


def baseline(root):
    cfg = json.loads(limited_text(root / "resources.json", 65536))
    if cfg.get("system") != "GENERAL":
        raise Stop("configuracao_nao_pertence_ao_general")
    legacy = Path(cfg["ledger_path"])
    if (not legacy.is_absolute() or legacy.drive.startswith("\\\\") or
        legacy.parent.name.lower() != "general-completion-research" or legacy.name.lower() != "ledger.jsonl"):
        raise Stop("historico_diferente_do_inventario_validado")
    for file in (root / "missions").glob("*/deepseek_state.json"):
        state = json.loads(limited_text(file, 1048576))
        if state.get("pending", False) is not False:
            raise Stop("reserva_anterior_pendente")
    rows = {}
    for line in limited_text(legacy, 8388608).splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        timestamp = datetime.fromisoformat(row["timestamp_utc"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise Stop("data_sem_fuso_no_historico")
        if timestamp < CUTOFF:
            continue
        reply_id = row.get("response_id")
        value = Decimal(str(row["estimated_cost_usd"]))
        if not isinstance(reply_id, str) or not ID.fullmatch(reply_id) or not value.is_finite() or not Decimal(0) <= value <= Decimal(2):
            raise Stop("lancamento_atual_nao_validado")
        # Round up, never down; duplicates with different costs block reconciliation.
        micros = int((value * 1_000_000).to_integral_value(rounding="ROUND_CEILING"))
        row_id = "legacy:" + sha256(reply_id.encode()).hexdigest()
        if row_id in rows and rows[row_id] != micros:
            raise Stop("recibo_legado_divergente")
        rows[row_id] = micros
    return rows


def opening(db, legacy):
    db.execute("BEGIN IMMEDIATE")
    try:
        tables = {t for t, in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not tables:
            db.execute("CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)")
            db.execute("INSERT INTO config VALUES (1,?)", (CAP,))
            db.execute("CREATE TABLE calls (id TEXT PRIMARY KEY, reserved INTEGER NOT NULL, actual INTEGER, receipt TEXT)")
        if db.execute("SELECT cap FROM config WHERE id=1").fetchone() != (CAP,):
            raise Stop("teto_geral_invalido")
        corrupt = db.execute("SELECT COUNT(*) FROM calls WHERE typeof(reserved)!='integer' OR reserved<=0 "
                             "OR (actual IS NOT NULL AND (typeof(actual)!='integer' OR actual<0 OR actual>reserved "
                             "OR receipt IS NULL OR receipt=''))").fetchone()[0]
        if corrupt:
            raise Stop("registro_compartilhado_invalido")
        for ident, actual in legacy.items():
            old = db.execute("SELECT actual FROM calls WHERE id=?", (ident,)).fetchone()
            if old is None:
                db.execute("INSERT INTO calls VALUES (?,?,?,?)", (ident, max(actual, 1), actual, '{"source":"legacy_general"}'))
            elif old != (actual,):
                raise Stop("historico_alterado")
        old_trial = db.execute("SELECT actual, receipt FROM calls WHERE id=?", (MISSION,)).fetchone()
        if old_trial:
            if old_trial[0] is None:
                raise Stop("chamada_anterior_incerta_nao_repetida")
            prior = json.loads(old_trial[1])
            if prior.get("request_sha256") != DIGEST or prior.get("cost_micro_usd") != old_trial[0]:
                raise Stop("recibo_local_divergente")
            db.execute("COMMIT")
            return prior
        spent, pending = db.execute(
            "SELECT COALESCE(SUM(actual),0), COUNT(CASE WHEN actual IS NULL THEN 1 END) FROM calls"
        ).fetchone()
        if pending or type(spent) is not int or not 0 <= spent <= CAP - RESERVE:
            raise Stop("saldo_da_missao_nao_disponivel")
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def reserve(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        spent, pending = db.execute(
            "SELECT COALESCE(SUM(actual),0), COUNT(CASE WHEN actual IS NULL THEN 1 END) FROM calls"
        ).fetchone()
        if pending or not 0 <= spent <= CAP - RESERVE:
            raise Stop("saldo_geral_mudou")
        db.execute("INSERT INTO calls(id,reserved) VALUES (?,?)", (MISSION, RESERVE))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def receipt(data):
    ident, model = data.get("id"), data.get("model")
    if not isinstance(ident, str) or not ID.fullmatch(ident) or model not in {"deepseek-flash", "DeepSeek-V4.1-Flash-1017"}:
        raise Stop("identidade_do_recibo_nao_validada")
    usage = data["usage"]
    inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
    cost = charge(inp, out)
    choice = data["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise Stop("resposta_nao_finalizada")
    answer = json.loads(choice["message"]["content"])
    question = answer.get("pergunta")
    valid = (answer.get("resultado") == 42 and isinstance(question, str) and 5 <= len(question) <= 240 and
             question.endswith("?") and not re.search(r"(?:https?://|sk-[A-Za-z0-9]{6,})", question))
    return {"mission": MISSION, "request_sha256": DIGEST, "provider_id": ident, "model": model, "input_tokens": inp,
            "output_tokens": out, "cost_micro_usd": cost, "synthetic_reply_verified": bool(valid),
            "followup_question": question if valid else None}


def main(execute):
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        raise Stop("execute_na_conta_windows_do_general")
    if not CUTOFF.date() <= datetime.now(timezone.utc).date() <= RATES_UNTIL:
        raise Stop("reconfira_tarifas_antes_de_executar")
    root = Path(os.environ["LOCALAPPDATA"]) / "GENERAL"
    expected = root / "general-eng-001" / "shared.sqlite3"
    configured = os.environ.get("GENERAL_SHARED_LEDGER")
    if configured and Path(configured).resolve() != expected.resolve():
        raise Stop("outro_banco_compartilhado_ja_configurado")
    with gateway_lock(root):
        legacy = baseline(root)
        key = protected_key(root / "deepseek_key.dpapi")
        status = request("/user/balance", key)
        wallet = sum((Decimal(b["total_balance"]) for b in status.get("balance_infos", []) if b.get("currency") == "USD"), Decimal(0))
        if status.get("is_available") is not True or not wallet.is_finite() or wallet * 1_000_000 < RESERVE:
            raise Stop("credito_deepseek_insuficiente")
        if not execute:
            return {"status": "preflight_sem_inferencia", "legacy_paid_micro_usd":sum(legacy.values()),
                    "absolute_reserve_micro_usd": RESERVE}
        expected.parent.mkdir(exist_ok=True)
        with closing(sqlite3.connect(expected, isolation_level=None, timeout=10)) as db:
            prior = opening(db, legacy)
            if prior:
                return {"status": "recibo_reutilizado_sem_nova_chamada", **prior}
            reserve(db)
            try:
                got = receipt(request("/chat/completions", key, BODY))
            except Exception as exc:
                safe = str(exc) if isinstance(exc, Stop) else ("http_" + str(exc.code) if isinstance(exc, HTTPError) else "retorno_inconclusivo")
                return {"status": "incerto_nao_repetir", "motivo": safe, "reserva_micro_usd": RESERVE}
            row = db.execute("UPDATE calls SET actual=?,receipt=? WHERE id=? AND actual IS NULL AND reserved>=?",
                             (got["cost_micro_usd"], json.dumps(got), MISSION, got["cost_micro_usd"]))
            if row.rowcount != 1:
                raise Stop("reserva_persistida_mas_recibo_nao_assentado")
            return {"status": "recibo_deepseek", **got}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    try:
        answer = main(parser.parse_args().execute)
        print(json.dumps(answer, ensure_ascii=True))
        sys.exit(2 if answer["status"].startswith("incerto") else 0)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Stop) else ("http_" + str(exc.code) if isinstance(exc, HTTPError) else "checagem_local_nao_conclusiva")
        print(json.dumps({"status": "bloqueado", "motivo": reason}, ensure_ascii=True))
        sys.exit(2)
