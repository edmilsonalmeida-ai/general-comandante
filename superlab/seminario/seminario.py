#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seminário ao vivo do SUPERLAB: debate entre GPT (Codex CLI), Grok (Grok CLI) e DeepSeek (API).

Somente biblioteca padrão do Python 3. Tudo em UTF-8 explícito.
A chave do DeepSeek é lida apenas da variável de ambiente DEEPSEEK_API_KEY e nunca é gravada.
"""
import argparse
import datetime as dt
import http.client
import ipaddress
import socket
import ssl
import stat
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation, ROUND_UP

VERSAO = "1.4.0"
GENESE = "0" * 64
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
ENV_CHAVE = "DEEPSEEK_API_KEY"
ENV_ZIP = "SEMINARIO_ZIP_PASS"
AQUI = os.path.dirname(os.path.abspath(__file__))

# Regras de orçamento fixas no código (não podem ser alteradas por opção ou configuração).
TETO_BASE_PADRAO = Decimal("0.05")
TETO_BASE_MAXIMO = Decimal("0.05")
EXTRA_MAXIMO = Decimal("1.00")
TETO_ABSOLUTO = Decimal("1.05")
EXTRA_AUTORIZADO_PADRAO = Decimal("1.00")
MAX_REDIRECIONAMENTOS = 3
RE_LIBERAR = re.compile(r"^\s*LIBERAR_EXTRA:\s*([0-9]+(?:[.,][0-9]+)?)\s*\|\s*(.+?)\s*$")


def _utf8_console():
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_utf8_console()


def agora():
    utc = dt.datetime.now(dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        cuiaba = utc.astimezone(ZoneInfo("America/Cuiaba"))
    except Exception:
        cuiaba = utc.astimezone(dt.timezone(dt.timedelta(hours=-4), "America/Cuiaba"))
    return utc.isoformat(timespec="milliseconds"), cuiaba.isoformat(timespec="milliseconds")


def sha256_texto(texto):
    if texto is None:
        texto = ""
    if not isinstance(texto, str):
        texto = json.dumps(texto, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def sha256_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


def canonico(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dizer(msg=""):
    print(msg, flush=True)


class ErroSeminario(Exception):
    pass


class ContaCongelada(ErroSeminario):
    """Orçamento congelado por liquidação duplicada; a sessão deve parar."""


def dec(valor, nome):
    try:
        d = Decimal(str(valor).replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ErroSeminario("Valor inválido para %s: %r" % (nome, valor))
    if not d.is_finite():
        raise ErroSeminario("Valor inválido para %s: %r" % (nome, valor))
    return d


class TravaArquivo:
    """Trava exclusiva do sistema operacional (msvcrt no Windows, fcntl nos demais)."""

    def __init__(self, caminho, tempo_limite=60):
        self.caminho = caminho
        self.tempo_limite = tempo_limite
        self.fh = None

    def __enter__(self):
        self.fh = open(self.caminho, "a+b")
        inicio = time.monotonic()
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() - inicio > self.tempo_limite:
                    self.fh.close()
                    raise ErroSeminario("Não foi possível obter a trava do registro: " + self.caminho)
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        finally:
            self.fh.close()
        return False


class Registro:
    """Registro JSONL somente de acréscimo, com cadeia de hashes SHA-256."""

    def __init__(self, pasta, testemunha=None):
        self.pasta = pasta
        self.sessao_id = os.path.basename(os.path.abspath(pasta))
        self._ja_gravou = False
        self.caminho = os.path.join(pasta, "sessao.jsonl")
        self.cabeca = os.path.join(pasta, "sessao.cabeca.json")
        self.trava = os.path.join(pasta, "sessao.lock")
        self.testemunha = os.path.abspath(testemunha) if testemunha else None
        if self.testemunha:
            base = os.path.normcase(os.path.realpath(pasta))
            alvo = os.path.normcase(os.path.realpath(self.testemunha))
            if alvo == base or alvo.startswith(base.rstrip(os.sep) + os.sep):
                raise ErroSeminario("A testemunha externa precisa ficar fora da pasta da sessão: " + self.testemunha)

    def _ler_testemunha(self):
        with open(self.testemunha, "r", encoding="utf-8") as f:
            return json.load(f)

    def _gravar_testemunha(self, seq, ultimo_hash):
        if not self.testemunha:
            return
        os.makedirs(os.path.dirname(self.testemunha) or ".", exist_ok=True)
        tmp = self.testemunha + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"sessao": os.path.basename(os.path.abspath(self.pasta)), "registros": seq,
                       "ultimo_hash": ultimo_hash, "atualizado_utc": agora()[0]}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.testemunha)

    def _ler_linhas(self):
        if not os.path.exists(self.caminho):
            return []
        with open(self.caminho, "r", encoding="utf-8") as f:
            return [l for l in f.read().split("\n") if l.strip()]

    def _novo(self):
        """Somente uma sessão recém-criada pode ainda não ter registro."""
        return (not self._ja_gravou and not os.path.lexists(self.caminho) and not os.path.lexists(self.cabeca)
                and not (self.testemunha and os.path.lexists(self.testemunha)))

    def verificar(self):
        try:
            linhas = self._ler_linhas()
        except (OSError, UnicodeError):
            return False, [], "registro ilegível"
        if not linhas:
            if os.path.exists(self.cabeca):
                return False, [], "o registro está vazio, mas a cabeça existe (registro apagado?)"
            return False, [], "o registro está vazio ou ausente: falta o evento inicial 'inicio'"
        registros = []
        anterior = GENESE
        for i, linha in enumerate(linhas, start=1):
            try:
                reg = json.loads(linha)
            except ValueError:
                return False, registros, "linha %d não é JSON válido" % i
            if not isinstance(reg, dict):
                return False, registros, "linha %d não é um objeto JSON" % i
            if i == 1:
                if reg.get("tipo") != "inicio":
                    return False, registros, "o primeiro evento não é 'inicio' (evento inicial ausente?)"
                if reg.get("sessao_id") != self.sessao_id:
                    return False, registros, "o evento inicial não contém o identificador desta sessão"
                if reg.get("hash_genese") != GENESE or reg.get("hash_anterior") != GENESE:
                    return False, registros, "o evento inicial não contém o hash de gênese"
            elif reg.get("tipo") == "inicio":
                return False, registros, "evento 'inicio' repetido na linha %d" % i
            h = reg.get("hash")
            corpo = {k: v for k, v in reg.items() if k != "hash"}
            if reg.get("seq") != i:
                return False, registros, "sequência quebrada na linha %d (linha apagada ou inserida?)" % i
            if reg.get("hash_anterior") != anterior:
                return False, registros, "encadeamento quebrado na linha %d" % i
            if sha256_texto(canonico(corpo)) != h:
                return False, registros, "conteúdo alterado na linha %d" % i
            anterior = h
            registros.append(reg)
        if not os.path.exists(self.cabeca):
            if registros:
                return False, registros, "arquivo de cabeça ausente (apagado?)"
        else:
            try:
                with open(self.cabeca, "r", encoding="utf-8") as f:
                    cab = json.load(f)
            except (ValueError, OSError):
                return False, registros, "arquivo de cabeça ilegível"
            if not isinstance(cab, dict):
                return False, registros, "arquivo de cabeça ilegível"
            if not registros:
                return False, registros, "o registro está vazio, mas a cabeça existe (registro apagado?)"
            if cab.get("registros") != len(registros):
                return False, registros, ("a cabeça indica %s registro(s), mas o registro tem %d "
                                          "(linhas finais apagadas ou cabeça adulterada?)" % (cab.get("registros"), len(registros)))
            if cab.get("ultimo_hash") != anterior:
                return False, registros, "a cabeça não confere com o último hash"
        if self.testemunha:
            if os.path.exists(self.testemunha):
                try:
                    t = self._ler_testemunha()
                    t_seq = int(t["registros"])
                    t_hash = t["ultimo_hash"]
                except (ValueError, OSError, KeyError, TypeError):
                    return False, registros, "testemunha externa ilegível"
                if t.get("sessao") not in (None, os.path.basename(os.path.abspath(self.pasta))):
                    return False, registros, "a testemunha externa pertence a outra sessão"
                if len(registros) < t_seq:
                    return False, registros, ("o registro foi revertido: tem %d registro(s), mas a testemunha externa "
                                              "registra %d" % (len(registros), t_seq))
                if t_seq >= 1 and registros[t_seq - 1].get("hash") != t_hash:
                    return False, registros, "o registro diverge da testemunha externa na posição %d" % t_seq
                if len(registros) != t_seq or anterior != t_hash:
                    return False, registros, ("o registro tem eventos não confirmados pela testemunha externa: "
                                              "%d registro(s), testemunha indica %d" % (len(registros), t_seq))
            elif registros:
                return False, registros, "testemunha externa ausente (apagada?)"
        return True, registros, "íntegro"

    def ler(self):
        ok, registros, motivo = self.verificar()
        if not ok:
            raise ErroSeminario("REGISTRO ADULTERADO OU CORROMPIDO: " + motivo)
        return registros

    def acrescentar(self, dados):
        with TravaArquivo(self.trava):
            reg = dict(dados)
            if self._novo():
                if reg.get("tipo") != "inicio":
                    raise ErroSeminario("REGISTRO ADULTERADO OU CORROMPIDO: o primeiro evento precisa ser 'inicio'")
                registros = []
                reg["sessao_id"] = self.sessao_id
                reg["hash_genese"] = GENESE
            else:
                registros = self.ler()
                if reg.get("tipo") == "inicio":
                    raise ErroSeminario("O registro já tem um evento 'inicio'.")
            anterior = registros[-1]["hash"] if registros else GENESE
            reg["seq"] = len(registros) + 1
            reg["hash_anterior"] = anterior
            reg.pop("hash", None)
            reg["hash"] = sha256_texto(canonico(reg))
            with open(self.caminho, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(reg, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            tmp = self.cabeca + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"registros": reg["seq"], "ultimo_hash": reg["hash"]}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.cabeca)
            self._ja_gravou = True
            self._gravar_testemunha(reg["seq"], reg["hash"])
            return reg


class Orcamento:
    def __init__(self, registro, teto_base, preco_entrada, preco_saida, max_tokens):
        self.registro = registro
        self.teto_base = Decimal(str(teto_base))
        self.preco_entrada = Decimal(str(preco_entrada))
        self.preco_saida = Decimal(str(preco_saida))
        self.max_tokens = int(max_tokens)

    def pior_caso(self, corpo_bytes):
        entrada = Decimal(len(corpo_bytes)) * self.preco_entrada / Decimal(1000000)
        saida = Decimal(self.max_tokens) * self.preco_saida / Decimal(1000000)
        return (entrada + saida).quantize(Decimal("0.000000001"), rounding=ROUND_UP)

    def teto_efetivo(self, registros=None):
        if registros is None:
            registros = self.registro.ler()
        extra = Decimal(0)
        for r in registros:
            if r.get("tipo") == "extra_liberado":
                extra += Decimal(r["valor_usd"])
        return min(self.teto_base + extra, TETO_ABSOLUTO), extra

    @staticmethod
    def estado(registros):
        reservas = {}
        liquidado = {}
        for r in registros:
            if r.get("tipo") == "orcamento_reserva":
                reservas[r["chamada"]] = Decimal(r["reserva_usd"])
            elif r.get("tipo") == "orcamento_liquidacao":
                liquidado[r["chamada"]] = Decimal(r["custo_usd"])
        comprometido = Decimal(0)
        reservado_total = Decimal(0)
        custo_real = Decimal(0)
        abertas = 0
        for ch, valor in reservas.items():
            reservado_total += valor
            if ch in liquidado:
                comprometido += liquidado[ch]
                custo_real += liquidado[ch]
            else:
                comprometido += valor
                abertas += 1
        return {
            "comprometido": comprometido,
            "reservado_total": reservado_total,
            "custo_real": custo_real,
            "reservas_abertas": abertas,
            "chamadas": len(reservas),
        }

    def _exigir_conta_ativa(self):
        for r in self.registro.ler():
            if r.get("tipo") == "orcamento_liquidacao" and r.get("conta_congelada"):
                raise ContaCongelada("CONTAS CONGELADAS: custo acima da reserva ou do teto na chamada %s. A sessão foi interrompida."
                                     % r.get("chamada"))
            if r.get("tipo") == "orcamento_liquidacao_duplicada":
                raise ContaCongelada("CONTAS CONGELADAS: liquidação duplicada da chamada %s. A sessão foi interrompida."
                                     % r.get("chamada"))

    def cabe(self, corpo_bytes):
        self._exigir_conta_ativa()
        pior = self.pior_caso(corpo_bytes)
        registros = self.registro.ler()
        est = self.estado(registros)
        teto, _ = self.teto_efetivo(registros)
        return est["comprometido"] + pior <= teto, pior, est, teto

    def reservar(self, chamada, corpo_bytes, contexto):
        with TravaArquivo(self.registro.trava + ".orcamento"):
            for r in self.registro.ler():
                if r.get("tipo") == "orcamento_reserva" and r.get("chamada") == chamada:
                    self.registro.acrescentar({
                        "tipo": "orcamento_reserva_duplicada", "chamada": chamada, "contexto": contexto,
                        "inicio_utc": agora()[0], "inicio_cuiaba": agora()[1],
                    })
                    raise ErroSeminario("Reserva recusada: o id de chamada %s já foi reservado." % chamada)
            ok, pior, est, teto = self.cabe(corpo_bytes)
            if not ok:
                self.registro.acrescentar({
                    "tipo": "orcamento_recusa", "chamada": chamada, "contexto": contexto,
                    "pior_caso_usd": str(pior), "comprometido_usd": str(est["comprometido"]),
                    "teto_efetivo_usd": str(teto), "inicio_utc": agora()[0], "inicio_cuiaba": agora()[1],
                })
                return None, pior, est, teto
            self.registro.acrescentar({
                "tipo": "orcamento_reserva", "chamada": chamada, "contexto": contexto,
                "bytes_payload": len(corpo_bytes), "max_tokens": self.max_tokens,
                "reserva_usd": str(pior), "comprometido_antes_usd": str(est["comprometido"]),
                "teto_efetivo_usd": str(teto), "inicio_utc": agora()[0], "inicio_cuiaba": agora()[1],
            })
            return True, pior, est, teto

    def liquidar(self, chamada, reserva, uso, motivo):
        with TravaArquivo(self.registro.trava + ".orcamento"):
            registros = self.registro.ler()
            anterior = next((r for r in registros if r.get("tipo") == "orcamento_liquidacao"
                             and r.get("chamada") == chamada), None)
            if anterior is not None:
                self.registro.acrescentar({
                    "tipo": "orcamento_liquidacao_duplicada", "chamada": chamada,
                    "liquidacao_original_seq": anterior["seq"], "liquidacao_original_hash": anterior["hash"],
                    "custo_original_usd": anterior.get("custo_usd"), "reserva_usd": str(reserva),
                    "conta_congelada": True, "motivo": motivo,
                    "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
                })
                raise ContaCongelada("CONTAS CONGELADAS: a chamada %s já foi liquidada. A sessão foi interrompida."
                                     % chamada)
            self._exigir_conta_ativa()
            return self._liquidar(chamada, reserva, uso, motivo)

    def _liquidar(self, chamada, reserva, uso, motivo):
        uso_valido = False
        uso_invalido = None
        if uso:
            if not isinstance(uso, dict):
                uso_invalido = "usage não é um objeto"
            else:
                for campo in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    if campo in uso and uso[campo] is not None:
                        v = uso[campo]
                        if isinstance(v, bool) or not isinstance(v, int):
                            uso_invalido = "%s não é inteiro" % campo
                        elif v < 0:
                            uso_invalido = "%s é negativo" % campo
                det = uso.get("completion_tokens_details")
                if isinstance(det, dict) and det.get("reasoning_tokens") is not None:
                    v = det.get("reasoning_tokens")
                    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                        uso_invalido = "reasoning_tokens inválido"
                if uso_invalido is None and isinstance(uso.get("prompt_tokens"), int) \
                        and isinstance(uso.get("completion_tokens"), int):
                    uso_valido = True
        if uso_invalido:
            self.registro.acrescentar({
                "tipo": "orcamento_usage_invalido", "chamada": chamada, "motivo": uso_invalido,
                "usage": uso if isinstance(uso, (dict, list, str, int, float)) else str(uso),
                "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
            })
        if uso_valido:
            saida_tokens = uso["completion_tokens"]
            detalhes = uso.get("completion_tokens_details") or {}
            raciocinio = detalhes.get("reasoning_tokens") if isinstance(detalhes, dict) else 0
            if isinstance(raciocinio, int) and not isinstance(raciocinio, bool) and raciocinio > saida_tokens:
                saida_tokens = raciocinio
            total = uso.get("total_tokens")
            if isinstance(total, int) and not isinstance(total, bool) and total - uso["prompt_tokens"] > saida_tokens:
                saida_tokens = total - uso["prompt_tokens"]
            custo = (Decimal(uso["prompt_tokens"]) * self.preco_entrada +
                     Decimal(saida_tokens) * self.preco_saida) / Decimal(1000000)
            base = "usage da API, tarifado pelo preço de pico sem cache"
        else:
            custo = reserva
            base = "sem usage: mantida a reserva integral (" + motivo + ")"
            if uso_invalido:
                base = "usage inválido recusado (%s): mantida a reserva integral" % uso_invalido
        custo = custo.quantize(Decimal("0.000000001"), rounding=ROUND_UP)
        registros = self.registro.ler()
        original = next((r for r in registros if r.get("tipo") == "orcamento_reserva"
                         and r.get("chamada") == chamada), None)
        reservado = Decimal(str(original["reserva_usd"])) if original is not None else Decimal(str(reserva))
        comprometido = self.estado(registros)["comprometido"]
        if original is not None:
            comprometido -= reservado
        teto, _ = self.teto_efetivo(registros)
        excedeu = custo > reservado or custo > Decimal(str(reserva)) or comprometido + custo > teto
        evento = {
            "tipo": "orcamento_liquidacao", "chamada": chamada, "custo_usd": str(custo),
            "reserva_usd": str(reserva), "usage": uso, "base": base,
            "fim_utc": agora()[0], "fim_cuiaba": agora()[1],
        }
        if excedeu:
            evento.update({"conta_congelada": True, "motivo_congelamento": "custo acima da reserva ou do teto",
                           "teto_efetivo_usd": str(teto)})
        self.registro.acrescentar(evento)
        if excedeu:
            raise ContaCongelada("CONTAS CONGELADAS: custo acima da reserva ou do teto na chamada %s. A sessão foi interrompida."
                                 % chamada)
        return custo


class Resultado:
    def __init__(self):
        self.ok = False
        self.texto = ""
        self.saida_bruta = ""
        self.stderr = ""
        self.codigo = None
        self.erro = ""
        self.requisicao = None
        self.resposta = None
        self.uso = None
        self.respondeu = False


# Prazos monotônicos: fim da sessão (câmara) e fim do turno atual. Toda operação longa usa
# min(tempo limite próprio, tempo restante do turno, tempo restante da sessão).
PRAZOS = {"sessao": None, "turno": None}


class PrazoEsgotado(ErroSeminario):
    pass


def tempo_restante():
    agora_m = time.monotonic()
    restantes = [p - agora_m for p in (PRAZOS["sessao"], PRAZOS["turno"]) if p is not None]
    return min(restantes) if restantes else None


def limitar_timeout(timeout):
    t = float(timeout)
    r = tempo_restante()
    if r is not None:
        t = min(t, r)
    return t


def executar_cli(part, prompt, timeout, pasta_tmp, cwd=None, camara=None):
    res = Resultado()
    timeout = limitar_timeout(timeout)
    if timeout <= 0:
        res.erro = "prazo da sessão ou do turno esgotado antes de iniciar o comando"
        return res
    comando = list(part["comando"])
    arquivo_prompt = None
    limite = int(part.get("limite_prompt_argv_chars", 20000))
    if part.get("prompt_via") == "argv" and len(prompt) > limite and part.get("comando_prompt_longo"):
        fd, arquivo_prompt = tempfile.mkstemp(prefix="prompt-", suffix=".txt", dir=pasta_tmp)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prompt)
        comando = list(part["comando_prompt_longo"])
    extras = list(part.get("_args_extras") or [])
    comando = [c.replace("{prompt}", prompt).replace("{prompt_file}", arquivo_prompt or "").replace("{camara}", camara or "") for c in comando]
    if extras:
        if len(comando) >= 2 and comando[1] == "exec":
            comando[2:2] = extras
        else:
            comando[1:1] = extras
    if os.name == "nt" and comando:
        comando[0] = shutil.which(comando[0]) or comando[0]
    ambiente = _ambiente_limpo()
    try:
        proc = subprocess.Popen(
            comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", env=ambiente, cwd=cwd or pasta_tmp,
        )
    except OSError as e:
        res.erro = "não foi possível iniciar o comando: %s" % e
        if arquivo_prompt and os.path.exists(arquivo_prompt):
            os.remove(arquivo_prompt)
        return res
    out, err = "", ""
    try:
        entrada = prompt if part.get("prompt_via") == "stdin" else None
        out, err = proc.communicate(input=entrada, timeout=timeout)
        res.codigo = proc.returncode
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            out, err = proc.communicate(timeout=10)
        except Exception:
            out, err = "", ""
        res.erro = "tempo esgotado (%s s)" % timeout
        res.codigo = proc.returncode
    finally:
        if arquivo_prompt and os.path.exists(arquivo_prompt):
            os.remove(arquivo_prompt)
    res.saida_bruta = out or ""
    res.stderr = err or ""
    if res.erro:
        return res
    if res.codigo != 0:
        res.erro = "código de saída %s" % res.codigo
        return res
    if part.get("formato_saida") == "streaming-json":
        partes = []
        erro_evento = None
        for linha in res.saida_bruta.splitlines():
            linha = linha.strip()
            if not linha:
                continue
            try:
                ev = json.loads(linha)
            except ValueError:
                continue
            if ev.get("type") == "text" and isinstance(ev.get("data"), str):
                partes.append(ev["data"])
            elif ev.get("type") == "end" and isinstance(ev.get("text"), str) and not partes:
                partes.append(ev["text"])
            elif ev.get("type") == "error":
                erro_evento = ev.get("message") or ev.get("data") or "erro"
        if erro_evento:
            res.erro = "evento de erro do Grok: %s" % erro_evento
            return res
        res.texto = "".join(partes).strip()
    else:
        res.texto = res.saida_bruta.strip()
    if not res.texto:
        res.erro = "resposta vazia"
        return res
    res.ok = True
    return res


def validar_url_deepseek(url):
    """A chave do DeepSeek só pode ser enviada para https://api.deepseek.com na porta 443."""
    if not isinstance(url, str) or not url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c == "\\" for c in url):
        raise ErroSeminario("RECUSADO: endereço do DeepSeek inválido; use somente https://api.deepseek.com.")
    try:
        p = urllib.parse.urlsplit(url)
        porta = p.port
    except ValueError:
        raise ErroSeminario("RECUSADO: endereço do DeepSeek inválido; use somente https://api.deepseek.com.")
    if (p.scheme.lower() != "https" or p.hostname != "api.deepseek.com"
            or (porta is not None and porta != 443) or p.netloc.endswith(":")
            or p.username is not None or p.password is not None or p.fragment):
        raise ErroSeminario("RECUSADO: o endereço do DeepSeek é fixo em https://api.deepseek.com (porta 443).")
    return url


def _enviar_post_fixado(partes, ip, porta, corpo_bytes, chave, timeout):
    """POST direto ao IP validado, sem usar proxies do ambiente."""
    host = partes.hostname
    caminho = urllib.parse.urlunsplit(("", "", partes.path or "/", partes.query, ""))
    conn = http.client.HTTPSConnection(host, porta, timeout=timeout, context=ssl.create_default_context())
    bruto = None
    try:
        bruto = socket.create_connection((ip, porta), timeout=timeout)
        conn.sock = conn._context.wrap_socket(bruto, server_hostname=host)
        conn.request("POST", caminho, body=corpo_bytes, headers={
            "Content-Type": "application/json", "Accept": "application/json",
            "Authorization": "Bearer " + chave, "Connection": "close"})
        resp = conn.getresponse()
        dados = resp.read()
        return resp.status, resp.getheader("Location"), dados.decode("utf-8", errors="replace")
    finally:
        if conn.sock is None and bruto is not None:
            try:
                bruto.close()
            except OSError:
                pass
        conn.close()


def _http_post(url, corpo_bytes, chave, timeout):
    timeout = limitar_timeout(timeout)
    if timeout <= 0:
        return None, "", "prazo da sessão ou do turno esgotado antes do envio"
    limite_final = time.monotonic() + timeout
    try:
        validar_url_deepseek(url)
        partes, ip, porta = _resolver_destino(url)
        restante = min(timeout, limite_final - time.monotonic())
        if restante <= 0:
            return None, "", "tempo esgotado"
        status, local, texto = _enviar_post_fixado(partes, ip, porta, corpo_bytes, chave, restante)
        # Cada reserva autoriza um único envio. Qualquer redirecionamento é recusado.
        if 300 <= status < 400:
            if local:
                validar_url_deepseek(urllib.parse.urljoin(url, local))
            return None, "", "RECUSADO: redirecionamentos não permitidos para o POST do DeepSeek (HTTP %d)" % status
        return status, texto, None
    except ErroSeminario as e:
        return None, "", str(e)
    except Exception as e:
        return None, "", "%s: %s" % (type(e).__name__, e)

def montar_requisicao_deepseek(cfg_ds, mensagens):
    res = Resultado()
    corpo = {
        "model": cfg_ds["modelo"],
        "messages": mensagens,
        "max_tokens": int(cfg_ds["max_tokens"]),
        "stream": False,
    }
    corpo.update(cfg_ds.get("_parametros") or {})
    corpo_bytes = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    res.requisicao = {
        "url": cfg_ds["url"],
        "metodo": "POST",
        "cabecalhos": {"Content-Type": "application/json", "Accept": "application/json",
                       "Authorization": "[REMOVIDO]"},
        "corpo": corpo,
    }
    return res, corpo_bytes


def completar_deepseek(res, cfg_ds, corpo_bytes, chave, timeout, mock=False, transporte=None):
    if mock:
        status, texto, erro = transporte(corpo_bytes)
    else:
        status, texto, erro = _http_post(cfg_ds["url"], corpo_bytes, chave, timeout)
    res.respondeu = status is not None
    try:
        corpo_resp = json.loads(texto) if texto else None
    except ValueError:
        corpo_resp = texto
    res.resposta = {"status": status, "corpo": corpo_resp}
    res.saida_bruta = texto or ""
    res.codigo = status
    if erro:
        res.erro = "falha de rede ou tempo esgotado: " + erro
        return res
    if status != 200:
        res.erro = "HTTP %s" % status
        return res
    if not isinstance(corpo_resp, dict):
        res.erro = "resposta não é JSON"
        return res
    res.uso = corpo_resp.get("usage")
    try:
        res.texto = (corpo_resp["choices"][0]["message"]["content"] or "").strip()
    except Exception:
        res.texto = ""
    tem_ferramentas = False
    try:
        tem_ferramentas = bool(corpo_resp["choices"][0]["message"].get("tool_calls"))
    except Exception:
        pass
    if not res.texto and not tem_ferramentas:
        res.erro = "resposta vazia"
        return res
    res.ok = True
    return res


class TransporteMock:
    """Simula a API do DeepSeek sem rede. SEMINARIO_MOCK_DEEPSEEK_TEXTO troca o texto simulado."""

    def __init__(self, falhar=False):
        self.enviados = 0
        self.falhar = falhar

    def __call__(self, corpo_bytes):
        self.enviados += 1
        if self.falhar:
            return None, "", "TimeoutError: simulado"
        corpo = json.loads(corpo_bytes.decode("utf-8"))
        ultima = corpo["messages"][-1]["content"]
        especial = mock_texto_eleicao("deepseek", ultima or "") if isinstance(ultima, str) else None
        if especial is None:
            especial_mcp = mcp_mock_chamadas(corpo)
            if especial_mcp:
                resp = {"id": "mock-%d" % self.enviados, "model": corpo["model"],
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": "",
                                    "tool_calls": especial_mcp}, "finish_reason": "tool_calls"}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}
                return 200, json.dumps(resp, ensure_ascii=False), None
        if especial is not None:
            resp = {"id": "mock-%d" % self.enviados, "model": corpo["model"],
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": especial}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}
            return 200, json.dumps(resp, ensure_ascii=False), None
        if corpo.get("tools") and corpo["messages"][-1].get("role") != "tool":
            chamadas = [
                {"id": "call_mock_1", "type": "function", "function": {"name": "listar_arquivos", "arguments": "{}"}},
                {"id": "call_mock_2", "type": "function", "function": {"name": "escrever_arquivo", "arguments": json.dumps(
                    {"caminho": "revisao_deepseek.md", "conteudo": "[SIMULADO] Revisão do DeepSeek: a reserva deve vir antes do envio.\n"}, ensure_ascii=False)}},
                {"id": "call_mock_3", "type": "function", "function": {"name": "ler_arquivo", "arguments": json.dumps({"caminho": "../fora_da_camara.txt"})}},
                {"id": "call_mock_4", "type": "function", "function": {"name": "executar_comando", "arguments": json.dumps({"comando": "echo teste-simulado-deepseek"})}},
            ]
            resp = {
                "id": "mock-%d" % self.enviados, "model": corpo["model"],
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "[SIMULADO] DeepSeek: vou inspecionar a câmara.",
                                                     "tool_calls": chamadas}, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": max(1, len(corpo_bytes) // 4), "completion_tokens": 60,
                          "total_tokens": max(1, len(corpo_bytes) // 4) + 60},
            }
            return 200, json.dumps(resp, ensure_ascii=False), None
        texto = os.environ.get("SEMINARIO_MOCK_DEEPSEEK_TEXTO") or \
            "[SIMULADO] DeepSeek: retomo o debate e proponho registrar cada reserva antes do envio."
        if corpo["messages"][-1].get("role") == "tool":
            texto = "[SIMULADO] DeepSeek: revisei a câmara com as ferramentas e registrei minha revisão em revisao_deepseek.md."
        if "pedido de RESUMO PARCIAL" in ultima:
            texto = "[SIMULADO] DeepSeek (resumo): até aqui o grupo discutiu orçamento, registro e captura."
        resp = {
            "id": "mock-%d" % self.enviados,
            "model": corpo["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": texto}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": max(1, len(corpo_bytes) // 4), "completion_tokens": 40,
                      "total_tokens": max(1, len(corpo_bytes) // 4) + 40},
        }
        return 200, json.dumps(resp, ensure_ascii=False), None


def cli_mock(pid, nome, prompt, falhar=False):
    res = Resultado()
    if falhar:
        res.codigo = 1
        res.stderr = "falha simulada de %s" % nome
        res.erro = "código de saída 1"
        return res
    forcado = os.environ.get("SEMINARIO_MOCK_%s_TEXTO" % pid.upper())
    especial = mock_texto_eleicao(pid, prompt)
    if especial is not None:
        texto = especial
    elif "pedido de RESUMO PARCIAL" in prompt:
        texto = "[SIMULADO] %s (resumo): síntese do debate até aqui, com pontos de acordo e divergência." % nome
    elif forcado:
        texto = forcado
    else:
        texto = "[SIMULADO] %s: concordo em parte e acrescento um argumento sobre o tema." % nome
    if pid == "grok":
        res.saida_bruta = "\n".join([
            json.dumps({"type": "thought", "data": "pensando"}, ensure_ascii=False),
            json.dumps({"type": "text", "data": texto}, ensure_ascii=False),
            json.dumps({"type": "end", "stopReason": "EndTurn"}, ensure_ascii=False),
        ])
    else:
        res.saida_bruta = texto + "\n"
    res.texto = texto
    res.codigo = 0
    res.ok = True
    return res


class Seminario:
    def __init__(self, cfg, args, pasta, mock, lider):
        self.cfg = cfg
        self.args = args
        self.pasta = pasta
        self.mock = mock
        self.lider = lider
        self.registro = Registro(pasta)
        self.falas = []
        self.resumo_atual = None
        self.transporte = TransporteMock(falhar="deepseek" in args.simular_falha)
        self.contador_chamadas = 0
        self.extras_usados_fala = set()
        self.modo = "debate"
        self.camara = None
        self.max_ferramentas = 15
        self.eleicao_ativa = bool((cfg.get("lideranca") or {}).get("eleicao", True))
        self.mandato = 0
        self.tipo_turno_atual = "fala"

    def _formatar(self, falas):
        return "\n\n".join("[Rodada %s | %s]\n%s" % (f["rodada"], f["nome"], f["texto"]) for f in falas)

    def montar_prompt(self, pid, rodada, pedido_resumo=False):
        part = self.cfg["participantes"][pid]
        cab = part["papel"].strip()
        if self.modo == "camara":
            extra_cfg = (self.cfg.get("camara", {}).get("participantes", {}) or {}).get(pid) or {}
            if extra_cfg.get("papel"):
                cab = extra_cfg["papel"].strip()
        if self.modo == "camara" and getattr(self, "contexto_camara", None):
            cab += "\n\n" + self.contexto_camara
        nota = ""
        if self.resumo_atual is not None:
            ate, texto, quem = self.resumo_atual
            usadas = [f for f in self.falas if f["n"] > ate]
            prefixo = "RESUMO PARCIAL DO DEBATE (escrito por %s):\n%s\n\nFALAS DESDE O RESUMO:\n" % (quem, texto)
        else:
            usadas = list(self.falas)
            prefixo = "TRANSCRIÇÃO COMPLETA ATÉ AGORA:\n"
        historico = prefixo + self._formatar(usadas)
        limite = int(self.cfg.get("limite_transcricao_chars", 60000))
        removidas = []
        while len(historico) > limite and len(usadas) > 1:
            alvo = usadas.pop(0)
            removidas.append(alvo["n"])
            historico = prefixo + self._formatar(usadas)
        if removidas:
            nota = ("\n\n[AVISO: %d fala(s) mais antiga(s) foram omitidas deste contexto por limite de tamanho. "
                    "A transcrição integral continua guardada no registro da sessão.]" % len(removidas))
            self.registro.acrescentar({
                "tipo": "truncamento", "participante": pid, "rodada": rodada,
                "falas_omitidas": removidas, "limite_chars": limite,
                "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
            })
            dizer("   (contexto truncado: %d fala(s) antiga(s) omitida(s); registrado)" % len(removidas))
        if pedido_resumo:
            tarefa = ("\n\nÉ a sua vez, %s, como líder da sessão. Este é um pedido de RESUMO PARCIAL: "
                      "escreva um resumo fiel do debate até agora, com os pontos de acordo, as divergências "
                      "e as propostas em aberto. Esse resumo será entregue aos próximos participantes." % part["nome"])
        else:
            tarefa = ("\n\nÉ a sua vez, %s. Rodada %d de %d. Dê a sua fala agora, respondendo ao debate."
                      % (part["nome"], rodada, self.rodadas))
        if pid == self.lider:
            tarefa += ("\n\nComo líder, se o teto do DeepSeek tiver sido atingido e você quiser liberar a verba extra, "
                       "escreva numa linha própria: LIBERAR_EXTRA: <valor em USD> | <justificativa>")
        return cab + "\n\n" + historico + nota + tarefa

    def turno(self, pid, rodada, tipo_fala="fala"):
        if hasattr(self, "orcamento"):
            self.orcamento._exigir_conta_ativa()
        part = self.cfg["participantes"][pid]
        pedido_resumo = tipo_fala == "resumo"
        prompt = self.montar_prompt(pid, rodada, pedido_resumo)
        if pid == "deepseek" and self.cfg.get("niveis"):
            self._prompt_preparo = prompt
            preparar_deepseek(self)
        ini_utc, ini_cuiaba = agora()
        rotulo = part["nome"] + (" (resumo do líder)" if pedido_resumo else "")
        if tipo_fala == "proposta":
            rotulo += " (proposta de abertura)"
        elif tipo_fala == "votacao":
            rotulo += " (voto para líder)" 
        dizer("\n--- Rodada %d | %s ---" % (rodada, rotulo))
        timeout = float(self.cfg.get("timeout_turno_s", 240))
        PRAZOS["turno"] = time.monotonic() + timeout
        timeout = limitar_timeout(timeout)
        orc_info = None
        tipo_atual = getattr(self, "tipo_turno_atual", tipo_fala)
        nivel = dict(_niveis(self)[pid]) if pid in (self.cfg.get("niveis") or {}) else None
        imagens = list(getattr(self, "imagens_turno", [])) if tipo_atual not in ("proposta", "votacao") else []
        lider_na_fala = self.lider
        args_extras = []
        if part["tipo"] == "cli":
            if nivel:
                if pid == "gpt":
                    args_extras += ["--model", nivel["modelo"], "-c", "model_reasoning_effort=" + json.dumps(nivel["esforco"])]
                elif pid == "grok":
                    args_extras += ["--model", nivel["modelo"], "--reasoning-effort", nivel["esforco"]]
            if pid == "gpt":
                args_extras += ["--image=" + im for im in imagens]
        if nivel:
            dizer("   (nível: %s — %s)" % (_desc_nivel(nivel), nivel.get("origem")))
        if part["tipo"] == "api":
            res, orc_info = self._turno_deepseek(part, prompt, timeout, rodada)
        elif self.mock:
            res = cli_mock(pid, part["nome"], prompt, falhar=pid in self.args.simular_falha)
            if self.modo == "camara" and res.ok and pid not in self.args.simular_falha and tipo_atual not in ("proposta", "votacao"):
                mock_editar_camara(pid, self.camara, len(self.falas) + 1)
        else:
            if self.modo == "camara" and tipo_atual not in ("proposta", "votacao"):
                part = self._part_camara(pid, part)
            part = dict(part)
            part["_args_extras"] = args_extras
            res = executar_cli(part, prompt, timeout, self.pasta, cwd=self.camara, camara=self.camara)
        fim_utc, fim_cuiaba = agora()
        status = "OK" if res.ok else "FALHOU"
        texto = res.texto if res.ok else "FALHOU: " + (res.erro or "sem detalhe")
        n = len(self.falas) + 1
        self.falas.append({"n": n, "rodada": rodada, "pid": pid, "nome": rotulo, "texto": texto,
                           "status": status, "tipo_fala": tipo_fala})
        if res.ok:
            dizer(texto)
        else:
            dizer("FALHOU (%s). O debate continua." % (res.erro or "sem detalhe"))
        registro = {
            "tipo": "turno", "fala": n, "tipo_fala": tipo_fala, "rodada": rodada,
            "falante": pid, "nome": rotulo, "status": status, "erro": res.erro,
            "inicio_utc": ini_utc, "fim_utc": fim_utc,
            "inicio_cuiaba": ini_cuiaba, "fim_cuiaba": fim_cuiaba,
            "prompt_enviado": prompt, "saida_bruta": res.saida_bruta, "texto": texto,
            "codigo_saida": res.codigo, "stderr": res.stderr,
            "requisicao_bruta": res.requisicao, "resposta_bruta": res.resposta,
            "sha256": {
                "prompt_enviado": sha256_texto(prompt),
                "saida_bruta": sha256_texto(res.saida_bruta),
                "stderr": sha256_texto(res.stderr),
                "requisicao_bruta": sha256_texto(res.requisicao) if res.requisicao is not None else None,
                "resposta_bruta": sha256_texto(res.resposta) if res.resposta is not None else None,
            },
        }
        if orc_info:
            registro["orcamento"] = orc_info
        if nivel:
            registro["nivel"] = nivel
        registro["lider_no_turno"] = lider_na_fala
        if imagens:
            registro["imagens"] = [{"arquivo": im, "sha256": sha256_arquivo(im)} for im in imagens]
        if args_extras:
            registro["argumentos_nivel_e_imagens"] = args_extras
        self.falas[-1]["lider_no_turno"] = lider_na_fala
        self.falas[-1]["mandato"] = getattr(self, "mandato", 0)
        self.registro.acrescentar(registro)
        if res.ok:
            processar_poderes(self, pid, n, texto, lider_na_fala, rodada, tipo_atual)
        if pedido_resumo and res.ok:
            self.resumo_atual = (n, texto, rotulo)
            self.registro.acrescentar({
                "tipo": "resumo_parcial", "fala": n, "rodada": rodada, "lider": pid,
                "efeito": "os próximos turnos recebem este resumo mais as falas posteriores, em vez do histórico completo",
                "quando_utc": fim_utc, "quando_cuiaba": fim_cuiaba,
            })
            dizer("   (resumo parcial registrado; próximos turnos recebem resumo + falas recentes)")
        elif pedido_resumo:
            self.registro.acrescentar({
                "tipo": "resumo_parcial_falhou", "fala": n, "rodada": rodada, "lider": pid,
                "efeito": "mantido o contexto anterior", "quando_utc": fim_utc, "quando_cuiaba": fim_cuiaba,
            })
        return self.falas[-1]

    def _ultima_fala_lider(self):
        for f in reversed(self.falas):
            if f["pid"] == self.lider and f["status"] == "OK":
                if getattr(self, "eleicao_ativa", False):
                    if f.get("tipo_fala") in ("proposta", "votacao") or f.get("lider_no_turno") != self.lider:
                        continue
                    if f.get("mandato") != getattr(self, "mandato", 0):
                        return None
                return f
        return None

    def _tentar_extra_meio_sessao(self, rodada):
        self.orcamento._exigir_conta_ativa()
        fala = self._ultima_fala_lider()
        if fala is None or fala["n"] in self.extras_usados_fala:
            return False
        pedido = None
        for linha in fala["texto"].splitlines():
            m = RE_LIBERAR.match(linha)
            if m:
                pedido = m
        if not pedido:
            return False
        self.extras_usados_fala.add(fala["n"])
        try:
            valor = dec(pedido.group(1), "LIBERAR_EXTRA")
        except ErroSeminario:
            valor = Decimal(-1)
        justificativa = pedido.group(2).strip()
        _, extra_atual = self.orcamento.teto_efetivo()
        motivo = None
        if valor <= 0:
            motivo = "valor inválido"
        elif not justificativa:
            motivo = "justificativa ausente"
        elif extra_atual + valor > EXTRA_MAXIMO:
            motivo = "o extra total passaria de US$ %s (já liberado US$ %s)" % (EXTRA_MAXIMO, extra_atual)
        elif extra_atual + valor > self._extra_autorizado_sessao():
            motivo = "o extra total passaria do extra autorizado para esta sessão (US$ %s; já liberado US$ %s)" % (
                self._extra_autorizado_sessao(), extra_atual)
        if motivo:
            self.registro.acrescentar({
                "tipo": "extra_recusado", "origem": "meio da sessão", "lider": self.lider, "fala_lider": fala["n"],
                "valor_pedido_usd": str(valor), "justificativa": justificativa, "motivo": motivo,
                "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
            })
            dizer("   (pedido LIBERAR_EXTRA do líder recusado: %s)" % motivo)
            return False
        self._registrar_extra_liberado("meio da sessão", valor, justificativa, fala_n=fala["n"], rodada=rodada)
        teto, extra = self.orcamento.teto_efetivo()
        dizer("   >>> EXTRA LIBERADO pelo líder %s: US$ %s | %s. Teto efetivo agora: US$ %s (extra total US$ %s)"
              % (self.lider, valor, justificativa, teto, extra))
        return True

    def _turno_deepseek(self, part, prompt, timeout, rodada):
        cfg_ds = _cfg_ds_ativa(self)
        mensagens = [{"role": "system", "content": part["papel"]}, {"role": "user", "content": prompt}]
        chave = os.environ.get(ENV_CHAVE, "")
        res, corpo_bytes = montar_requisicao_deepseek(cfg_ds, mensagens)
        self.contador_chamadas += 1
        chamada = "ds-%03d" % self.contador_chamadas
        cabe, _, _, _ = self.orcamento.cabe(corpo_bytes)
        if not cabe:
            self._tentar_extra_meio_sessao(rodada)
        ok, pior, est, teto = self.orcamento.reservar(chamada, corpo_bytes, "rodada %d" % rodada)
        if not ok:
            res.erro = ("orçamento insuficiente: pior caso US$ %s + comprometido US$ %s passa do teto efetivo US$ %s; "
                        "nada foi enviado" % (pior, est["comprometido"], teto))
            res.requisicao["enviada"] = False
            dizer("   (DeepSeek bloqueado pelo teto antes do envio)")
            return res, {"chamada": chamada, "enviada": False, "pior_caso_usd": str(pior)}
        if not self.mock and not chave:
            res.erro = "variável %s ausente" % ENV_CHAVE
            res.requisicao["enviada"] = False
            return res, {"chamada": chamada, "enviada": False, "reserva_usd": str(pior),
                         "observacao": "reserva mantida por segurança"}
        res.requisicao["enviada"] = True
        if os.environ.get("SEMINARIO_TEST_CRASH") == "apos_reserva":
            sys.stderr.write("queda simulada logo após a reserva\n")
            sys.stderr.flush()
            os._exit(86)
        res = completar_deepseek(res, cfg_ds, corpo_bytes, chave, timeout, mock=self.mock, transporte=self.transporte)
        res.requisicao["enviada"] = True
        info = {"chamada": chamada, "enviada": True, "reserva_usd": str(pior)}
        if res.respondeu:
            custo = self.orcamento.liquidar(chamada, pior, res.uso, res.erro or "resposta recebida")
            info["custo_usd"] = str(custo)
        else:
            info["custo_usd"] = None
            info["observacao"] = "sem resposta após o envio: reserva mantida (falha fechada), sem nova tentativa"
            self.registro.acrescentar({
                "tipo": "orcamento_reserva_mantida", "chamada": chamada, "reserva_usd": str(pior),
                "motivo": res.erro, "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
            })
        return res, info

    def executar(self, teto_base, origem_teto, extra_inicial, justificativa_extra, rodadas, resumo_a_cada):
        self.rodadas = rodadas
        cfg_ds = self.cfg["deepseek"]
        precos = cfg_ds["precos"]
        self.orcamento = Orcamento(self.registro, teto_base, precos["entrada_sem_cache_por_milhao"],
                                   precos["saida_por_milhao"], cfg_ds["max_tokens"])
        ini_utc, ini_cuiaba = agora()
        ordem = list(self.cfg["ordem"])
        self.registro.acrescentar({
            "tipo": "inicio", "versao": VERSAO, "modo": "simulado" if self.mock else "ao_vivo",
            "testemunha_externa": bool(self.registro.testemunha),
            "tema": self.cfg["tema"], "lider": self.lider, "ordem": ordem, "rodadas": rodadas,
            "regra_encerramento": self.cfg.get("regra_encerramento"),
            "resumo_a_cada": resumo_a_cada,
            "teto_base_usd_deepseek": str(teto_base), "origem_teto": origem_teto,
            "teto_absoluto_usd": str(TETO_ABSOLUTO), "extra_maximo_usd": str(EXTRA_MAXIMO),
            "extra_autorizado_usd": str(self._extra_autorizado_sessao()),
            "max_tokens_deepseek": cfg_ds["max_tokens"], "precos": precos,
            "inicio_utc": ini_utc, "inicio_cuiaba": ini_cuiaba,
        })
        _preparar_apos_inicio(self)
        if extra_inicial > 0 and self.eleicao_ativa:
            self.extra_inicial_pendente = {"extra": extra_inicial, "justificativa": justificativa_extra, "lider": self.lider}
        elif extra_inicial > 0:
            self._registrar_extra_liberado("início da sessão", extra_inicial, justificativa_extra)
        teto_ef, extra = self.orcamento.teto_efetivo()
        dizer("=" * 70)
        dizer("SEMINÁRIO AO VIVO DO SUPERLAB  (%s)" % ("MODO SIMULADO, sem rede" if self.mock else "AO VIVO"))
        dizer("Tema: %s" % self.cfg["tema"])
        dizer("Líder da sessão: %s | Ordem: %s | Rodadas: %d" % (("a eleger" if self.eleicao_ativa else self.lider), " -> ".join(ordem), rodadas))
        dizer("Teto base do DeepSeek nesta sessão: US$ %s (origem: %s)" % (teto_base, origem_teto))
        dizer("Teto efetivo do DeepSeek: US$ %s | extra liberado: US$ %s | teto absoluto fixo: US$ %s"
              % (teto_ef, extra, TETO_ABSOLUTO))
        dizer("Extra autorizado nesta sessão (o líder decide até este valor): US$ %s" % self._extra_autorizado_sessao())
        if extra_inicial > 0 and self.eleicao_ativa:
            dizer("Extra inicial de US$ %s aguardando a eleição do líder (indicado: %s)." % (extra_inicial, self.lider))
        elif extra_inicial > 0:
            dizer("EXTRA LIBERADO pelo líder %s no início: US$ %s | %s" % (self.lider, extra_inicial, justificativa_extra))
        if resumo_a_cada:
            dizer("Resumo parcial: o líder escreve um resumo a cada %d rodada(s)." % resumo_a_cada)
        dizer("=" * 70)

        mod = self.cfg["moderador"]
        nomes = ", ".join(self.cfg["participantes"][p]["nome"] for p in ordem)
        abertura = mod["abertura"].format(
            tema=self.cfg["tema"], participantes=nomes, lider=("a eleger pelos participantes" if self.eleicao_ativa else self.lider), rodadas=rodadas,
            ordem=" -> ".join(ordem), regra=self.cfg.get("regra_encerramento", ""))
        self.falas.append({"n": 1, "rodada": 0, "pid": "moderador", "nome": mod["nome"], "texto": abertura,
                           "status": "OK", "tipo_fala": "abertura"})
        self.registro.acrescentar({
            "tipo": "turno", "fala": 1, "tipo_fala": "abertura", "rodada": 0, "falante": "moderador",
            "nome": mod["nome"], "status": "OK", "erro": "",
            "inicio_utc": ini_utc, "fim_utc": ini_utc, "inicio_cuiaba": ini_cuiaba, "fim_cuiaba": ini_cuiaba,
            "prompt_enviado": "", "saida_bruta": abertura, "texto": abertura, "codigo_saida": None, "stderr": "",
            "requisicao_bruta": None, "resposta_bruta": None,
            "sha256": {"prompt_enviado": sha256_texto(""), "saida_bruta": sha256_texto(abertura),
                       "stderr": sha256_texto(""), "requisicao_bruta": None, "resposta_bruta": None},
        })
        dizer("\n--- %s ---" % mod["nome"])
        dizer(abertura)

        if self.eleicao_ativa:
            eleger(self, 1)
        rodada = 1
        while rodada <= self.rodadas:
            for pid in ordem:
                self.turno(pid, rodada)
            if resumo_a_cada and rodada % resumo_a_cada == 0:
                self.turno(self.lider, rodada, tipo_fala="resumo")
            if self.eleicao_ativa and rodada < self.rodadas:
                eleger(self, rodada + 1)
            rodada += 1

        registros = self.registro.ler()
        est = Orcamento.estado(registros)
        teto_ef, extra = self.orcamento.teto_efetivo(registros)
        fim_utc, fim_cuiaba = agora()
        falhas = [f["nome"] for f in self.falas if f["status"] != "OK"]
        self.registro.acrescentar({
            "tipo": "fim", "fim_utc": fim_utc, "fim_cuiaba": fim_cuiaba,
            "teto_base_usd_deepseek": str(teto_base),
            "extra_liberado_total_usd": str(extra),
            "teto_efetivo_usd_deepseek": str(teto_ef),
            "deepseek_custo_real_usd": str(est["custo_real"]),
            "deepseek_total_reservado_usd": str(est["reservado_total"]),
            "deepseek_comprometido_usd": str(est["comprometido"]),
            "deepseek_reservas_abertas": est["reservas_abertas"],
            "deepseek_chamadas_reservadas": est["chamadas"],
            "falas": len(self.falas), "falhas": falhas,
        })
        dizer("\n" + "=" * 70)
        dizer("FIM DO SEMINÁRIO")
        dizer("Teto efetivo do DeepSeek: US$ %s (base US$ %s + extra US$ %s)" % (teto_ef, teto_base, extra))
        dizer("DeepSeek: custo real US$ %s | total reservado US$ %s | reservas em aberto (contadas): %d"
              % (est["custo_real"], est["reservado_total"], est["reservas_abertas"]))
        if falhas:
            dizer("Turnos com FALHOU: " + ", ".join(falhas))
        return est


def _segredos():
    vals = []
    for nome in [ENV_CHAVE, ENV_ZIP] + sorted(SEGREDOS_EXTRAS):
        v = os.environ.get(nome, "")
        if v and len(v) >= 6:
            vals.append(v)
    return vals


def varrer_segredos(pasta):
    achados = []
    segredos = [s.encode("utf-8") for s in _segredos()]
    if not segredos:
        return achados
    for raiz, _, arquivos in os.walk(pasta):
        for a in arquivos:
            caminho = os.path.join(raiz, a)
            with open(caminho, "rb") as f:
                dados = f.read()
            achou = any(s in dados for s in segredos)
            if not achou and a.endswith(".zip") and zipfile.is_zipfile(caminho):
                try:
                    with zipfile.ZipFile(caminho) as z:
                        for info in z.infolist():
                            if info.flag_bits & 1:
                                continue
                            conteudo = z.read(info)
                            if any(s in conteudo for s in segredos):
                                achou = True
                                break
                except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile):
                    pass
            if achou:
                achados.append(os.path.relpath(caminho, pasta))
    return achados


def gerar_conversa(registros, pasta):
    inicio = next((r for r in registros if r.get("tipo") == "inicio"), {})
    fim = next((r for r in registros if r.get("tipo") == "fim"), {})
    eventos_da_fala = {}
    eventos_apos_fala = {}
    ultima_fala = None
    for r in registros:
        t = r.get("tipo")
        if t == "turno":
            ultima_fala = r["fala"]
        elif t in ("nivel_fallback", "nivel_escolhido", "nivel_recusado", "rodadas_definidas", "rodadas_recusadas", "poder_recusado"):
            eventos_da_fala.setdefault(r.get("fala"), []).append(r)
        elif t in ("voto_lider", "apuracao_lider", "lider_impedido", "troca_lider", "lider_mantido",
                   "mcp_iniciado", "mcp_falhou", "mcp_ignorado", "mcp_encerrado"):
            alvo = ultima_fala if ultima_fala is not None else 0
            eventos_apos_fala.setdefault(alvo, []).extend(["", "- " + descrever_evento(r)])
    ferramentas_da_fala = {}
    etapas_da_fala = {}
    for r in registros:
        if r.get("tipo") == "ferramenta":
            ferramentas_da_fala.setdefault(r.get("fala"), []).append(r)
        elif r.get("tipo") == "deepseek_etapa":
            etapas_da_fala.setdefault(r.get("fala"), []).append(r)
        elif r.get("tipo") == "mcp_chamada":
            ferramentas_da_fala.setdefault(r.get("fala"), []).append({
                "ferramenta": "MCP %s/%s" % (r.get("servidor"), r.get("ferramenta_mcp")),
                "argumentos": r.get("argumentos"), "resultado": r.get("resultado")})
    l = []
    l.append("# Conversa completa — Seminário ao vivo")
    l.append("")
    l.append("## Resumo (preencher)")
    l.append("")
    l.append("- Tema: %s" % inicio.get("tema", ""))
    l.append("- Modo: %s" % inicio.get("modo", ""))
    apuracoes = [x for x in registros if x.get("tipo") == "apuracao_lider"]
    if apuracoes:
        l.append("- Líderes eleitos por rodada: " + "; ".join("rodada %s: %s" % (x["rodada_eleita"], x["vencedor"]) for x in apuracoes))
    else:
        l.append("- Líder da sessão: %s" % inicio.get("lider", ""))
    if inicio.get("modo") == "camara":
        l.append("- Câmara: %s | Máximo de turnos: %s | Tempo máximo: %s min" % (
            inicio.get("camara", ""), inicio.get("max_turnos", ""), inicio.get("tempo_max_min", "")))
        l.append("- Turnos realizados: %s | Motivo da saída: %s" % (fim.get("turnos", ""), fim.get("motivo_saida", "")))
    else:
        l.append("- Rodadas: %s | Ordem: %s" % (inicio.get("rodadas", ""), " -> ".join(inicio.get("ordem", []))))
    l.append("- Resumo parcial a cada N rodadas: %s" % (inicio.get("resumo_a_cada") or "desligado"))
    l.append("- Teto base do DeepSeek: US$ %s (origem: %s)" % (inicio.get("teto_base_usd_deepseek", ""), inicio.get("origem_teto", "")))
    l.append("- Extra liberado (total): US$ %s" % fim.get("extra_liberado_total_usd", ""))
    l.append("- Teto efetivo do DeepSeek: US$ %s (teto absoluto fixo: US$ %s)" % (
        fim.get("teto_efetivo_usd_deepseek", ""), inicio.get("teto_absoluto_usd", "")))
    l.append("- DeepSeek: custo real US$ %s | total reservado US$ %s | reservas em aberto: %s" % (
        fim.get("deepseek_custo_real_usd", ""), fim.get("deepseek_total_reservado_usd", ""),
        fim.get("deepseek_reservas_abertas", "")))
    extras = [r for r in registros if r.get("tipo") in ("extra_liberado", "extra_recusado")]
    if extras:
        l.append("- Liberações de extra:")
        for r in extras:
            if r["tipo"] == "extra_liberado":
                l.append("  - seq %d | LIBERADO (%s) pelo líder %s: US$ %s | %s" % (
                    r["seq"], r.get("origem"), r.get("lider"), r.get("valor_usd"), r.get("justificativa")))
            else:
                l.append("  - seq %d | RECUSADO (%s): US$ %s | %s | motivo: %s" % (
                    r["seq"], r.get("origem"), r.get("valor_pedido_usd"), r.get("justificativa"), r.get("motivo")))
    else:
        l.append("- Liberações de extra: nenhuma")
    l.append("- Veredito: (preencher)")
    l.append("- Pontos de acordo: (preencher)")
    l.append("- Divergências: (preencher)")
    l.append("- Pendências: (preencher)")
    l.append("")
    l.append("## Registro de eventos especiais")
    l.append("")
    especiais = [r for r in registros if r.get("tipo") in (
        "truncamento", "resumo_parcial", "resumo_parcial_falhou", "orcamento_recusa", "orcamento_reserva_mantida",
        "extra_liberado", "extra_recusado", "saida_da_camara", "snapshot_truncado", "ferramenta", "imagem_anexada", "nivel_fallback",
        "verificacao_revogacao", "revogacao_nao_comprovada", "orcamento_liquidacao_duplicada", "link_ignorado", "orcamento_usage_invalido", "orcamento_reserva_duplicada")]
    if not especiais:
        l.append("- Nenhum truncamento, resumo parcial, bloqueio de orçamento ou liberação de extra.")
    for r in especiais:
        l.append("- seq %d | %s | %s" % (r["seq"], r["tipo"], json.dumps(
            {k: v for k, v in r.items() if k not in ("hash", "hash_anterior", "seq", "tipo")}, ensure_ascii=False)))
    l.append("")
    l.append("## Conversa (verbatim, em ordem cronológica)")
    l.extend(eventos_apos_fala.get(0, []))
    for r in registros:
        if r.get("tipo") != "turno":
            continue
        l.append("")
        l.append("### Fala %d — Rodada %s — %s — %s" % (r["fala"], r["rodada"], r["nome"], r["status"]))
        l.append("")
        l.append("- Início: %s (UTC) | %s (Cuiabá)" % (r["inicio_utc"], r["inicio_cuiaba"]))
        l.append("- Fim: %s (UTC) | %s (Cuiabá)" % (r["fim_utc"], r["fim_cuiaba"]))
        if r.get("nivel"):
            l.append("- Nível usado: %s (%s)" % (_desc_nivel(r["nivel"]), r["nivel"].get("origem", "")))
        if r.get("imagens"):
            l.append("- Imagens disponibilizadas: " + ", ".join(os.path.basename(i["arquivo"]) for i in r["imagens"]))
        if "lider_no_turno" in r:
            l.append("- Líder no turno: %s" % (r.get("lider_no_turno") or "ainda não eleito"))
        l.append("")
        l.append(r["texto"])
        for ev in eventos_da_fala.get(r["fala"], []):
            l.append("")
            l.append("- " + descrever_evento(ev))
        for bloco in eventos_apos_fala.get(r["fala"], []):
            l.append(bloco)
        for et in etapas_da_fala.get(r["fala"], []):
            l.append("")
            l.append("#### Etapa %s do turno do DeepSeek (chamada %s) — %s" % (
                et.get("etapa"), et.get("chamada"), et.get("status")))
            msg = None
            try:
                msg = et["resposta_bruta"]["corpo"]["choices"][0]["message"]
            except Exception:
                msg = None
            if isinstance(msg, dict):
                if msg.get("content"):
                    l.append("")
                    l.append(str(msg.get("content")))
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    l.append("")
                    l.append("- Pediu a ferramenta %s com argumentos: %s" % (fn.get("name"), fn.get("arguments")))
            else:
                l.append("")
                l.append("(sem mensagem do assistente nesta etapa)")
        for f in ferramentas_da_fala.get(r["fala"], []):
            l.append("")
            l.append("#### Ferramenta usada por %s: %s" % (r["nome"], f.get("ferramenta")))
            l.append("")
            l.append("Argumentos:")
            l.append("")
            l.append("    " + json.dumps(f.get("argumentos"), ensure_ascii=False))
            l.append("")
            l.append("Resultado:")
            l.append("")
            for linha in str(f.get("resultado", "")).split("\n"):
                l.append("    " + linha)
    l.append("")
    caminho = os.path.join(pasta, "conversa-completa.md")
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(l))
    return caminho


def exportar(pasta, registro):
    ok, registros, motivo = registro.verificar()
    if not ok:
        raise ErroSeminario("Exportação abortada: " + motivo)
    gerar_conversa(registros, pasta)
    achados = varrer_segredos(pasta)
    if achados:
        raise ErroSeminario("EXPORTAÇÃO ABORTADA: valor de segredo encontrado em: " + ", ".join(sorted(set(achados))))
    arquivos = {}
    for a in sorted(os.listdir(pasta)):
        caminho = os.path.join(pasta, a)
        if os.path.isfile(caminho) and a != "manifest.json" and not a.endswith(".zip"):
            arquivos[a] = sha256_arquivo(caminho)
    manifesto = {
        "gerado_em_utc": agora()[0], "gerado_em_cuiaba": agora()[1],
        "versao": VERSAO, "registro_integro": True,
        "ultimo_hash": registros[-1]["hash"] if registros else GENESE,
        "registros": len(registros), "arquivos": arquivos,
    }
    with open(os.path.join(pasta, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifesto, f, ensure_ascii=False, indent=2)
    sete = shutil.which("7z") or shutil.which("7za") or shutil.which("7z.exe")
    senha = os.environ.get(ENV_ZIP, "")
    if sete and senha:
        destino = os.path.join(pasta, "seminario-sessao.zip")
        if os.path.exists(destino):
            os.remove(destino)
        alvos = [os.path.join(pasta, a) for a in sorted(os.listdir(pasta)) if a != "seminario-sessao.zip"]
        zip_info = gerar_zip_aes(sete, destino, alvos, senha, pasta)
    elif not sete:
        zip_info = "ZIP não gerado: 7-Zip não encontrado."
    else:
        zip_info = "ZIP não gerado: variável %s não definida." % ENV_ZIP
    if varrer_segredos(pasta):
        raise ErroSeminario("EXPORTAÇÃO ABORTADA: valor de segredo encontrado após a exportação.")
    return zip_info


def _zip_esta_cifrado(sete, destino):
    """Confere que todas as entradas do ZIP estão cifradas (7z l -slt mostra 'Encrypted = +').

    O 7-Zip só lê a senha da entrada padrão ao criar o arquivo; em '7z t' ele não a lê. Por isso a
    conferência não usa a senha: verifica que o pacote existe e que nenhum arquivo ficou sem cifra.
    """
    try:
        p = subprocess.run([sete, "l", "-slt", destino], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=120,
                           env=_ambiente_limpo())
    except (OSError, subprocess.TimeoutExpired):
        return False
    if p.returncode != 0:
        return False
    marcas = [l.strip() for l in p.stdout.splitlines() if l.strip().startswith("Encrypted = ")]
    return bool(marcas) and all(m == "Encrypted = +" for m in marcas)


def gerar_zip_aes(sete, destino, alvos, senha, pasta):
    """Gera o ZIP AES-256 sem colocar a senha na linha de comando.

    1. O 7-Zip é chamado com '-p' sem valor e lê a senha da entrada padrão (pipe), que não aparece
       na lista de processos. O resultado é conferido com '7z l -slt': todas as entradas precisam estar cifradas.
    2. Se a conferência falhar (alguma versão do 7-Zip que não leia a senha da entrada padrão),
       o ZIP é apagado e refeito com a senha num arquivo temporário de permissão restrita (0600),
       fora da pasta da sessão, apagado logo em seguida. Nesse caso o 7-Zip continua sem a senha
       nos argumentos: a entrada padrão é redirecionada do arquivo.
    """
    def rodar_7z(entrada_texto=None, entrada_arquivo=None):
        kwargs = {}
        fh = None
        try:
            if entrada_arquivo:
                fh = open(entrada_arquivo, "rb")
                kwargs["stdin"] = fh
            p = subprocess.run([sete, "a", "-tzip", "-mem=AES256", "-p", destino] + alvos,
                               input=entrada_texto, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               encoding="utf-8", errors="replace", timeout=300, env=_ambiente_limpo(), **kwargs)
            return p.returncode
        except (OSError, subprocess.TimeoutExpired):
            return None
        finally:
            if fh:
                fh.close()

    metodo = "entrada padrão"
    codigo = rodar_7z(entrada_texto=senha + "\n")
    if not (codigo == 0 and os.path.exists(destino) and _zip_esta_cifrado(sete, destino)):
        if os.path.exists(destino):
            os.remove(destino)
        metodo = "arquivo temporário restrito"
        fd, tmp_senha = tempfile.mkstemp(prefix="seminario-zip-")
        try:
            try:
                os.chmod(tmp_senha, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(senha + "\n")
            codigo = rodar_7z(entrada_arquivo=tmp_senha)
        finally:
            try:
                os.remove(tmp_senha)
            except OSError:
                pass
        if not (codigo == 0 and os.path.exists(destino) and _zip_esta_cifrado(sete, destino)):
            if os.path.exists(destino):
                os.remove(destino)
            return "falha ao gerar ZIP (código %s)" % codigo
    return "ZIP AES-256 gerado: seminario-sessao.zip (senha enviada ao 7-Zip por %s, nunca na linha de comando)" % metodo


def validar_precos(cfg):
    ds = cfg.get("deepseek") or {}
    p = ds.get("precos") or {}
    for campo in ("fonte", "consultado_em", "entrada_sem_cache_por_milhao", "saida_por_milhao"):
        if p.get(campo) in (None, ""):
            raise ErroSeminario("Preços do DeepSeek ausentes ou incompletos (campo %s). Execução recusada." % campo)
    if not isinstance(ds.get("max_tokens"), int) or ds["max_tokens"] <= 0:
        raise ErroSeminario("max_tokens do DeepSeek é obrigatório e deve ser inteiro positivo. Execução recusada.")
    try:
        data = dt.date.fromisoformat(p["consultado_em"])
    except ValueError:
        raise ErroSeminario("Data dos preços inválida. Execução recusada.")
    dias = (dt.date.today() - data).days
    validade = int(ds.get("precos_validade_dias", 30))
    if dias > validade:
        raise ErroSeminario("Preços do DeepSeek consultados há %d dias (limite %d). Confira %s e atualize a configuração."
                            % (dias, validade, p["fonte"]))
    if dias < -1:
        raise ErroSeminario("Data dos preços está no futuro. Execução recusada.")
    tabelas = [("precos", p)] + [("precos_por_modelo.%s" % m, v) for m, v in (ds.get("precos_por_modelo") or {}).items()]
    for nome, tabela in tabelas:
        if not isinstance(tabela, dict):
            raise ErroSeminario("Tabela de preços inválida (%s). Execução recusada." % nome)
        for campo, valor in tabela.items():
            if not (campo.endswith("_por_milhao")):
                continue
            try:
                v = Decimal(str(valor))
            except (InvalidOperation, ValueError):
                v = None
            if v is None or not v.is_finite() or v <= 0:
                raise ErroSeminario("Preço do DeepSeek precisa ser maior que zero (%s.%s = %r). Execução recusada."
                                    % (nome, campo, valor))
    for campo in ("entrada_sem_cache_por_milhao", "saida_por_milhao"):
        try:
            v = Decimal(str(p[campo]))
        except (InvalidOperation, ValueError):
            v = None
        if v is None or not v.is_finite() or v <= 0:
            raise ErroSeminario("Preço do DeepSeek precisa ser maior que zero (%s). Execução recusada." % campo)


def carregar_config(caminho):
    with open(caminho, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    for pid in cfg["ordem"]:
        if pid not in cfg["participantes"]:
            raise ErroSeminario("Participante da ordem não configurado: " + pid)
    ds = cfg.get("deepseek") or {}
    if "url" not in ds:
        raise ErroSeminario("O endereço do DeepSeek é obrigatório: %s" % DEEPSEEK_URL)
    validar_url_deepseek(ds["url"])
    return cfg


def resolver_orcamento(cfg, args):
    ds = cfg["deepseek"]
    if args.teto_usd is not None:
        teto, origem = dec(args.teto_usd, "--teto-usd"), "opção --teto-usd"
    elif ds.get("teto_usd") is not None:
        teto, origem = dec(ds["teto_usd"], "teto_usd da configuração"), "configuração"
    else:
        teto, origem = TETO_BASE_PADRAO, "padrão"
    if teto <= 0:
        raise ErroSeminario("O teto base precisa ser maior que zero.")
    if teto > TETO_BASE_MAXIMO:
        raise ErroSeminario("O teto base não pode passar de US$ %s. Acima disso só com extra liberado pelo líder." % TETO_BASE_MAXIMO)
    if args.extra_usd is not None:
        extra = dec(args.extra_usd, "--extra-usd")
    elif ds.get("extra_usd") is not None:
        extra = dec(ds["extra_usd"], "extra_usd da configuração")
    else:
        extra = Decimal(0)
    if extra < 0:
        raise ErroSeminario("O extra não pode ser negativo.")
    if extra > EXTRA_MAXIMO:
        raise ErroSeminario("O extra não pode passar de US$ %s. Execução recusada." % EXTRA_MAXIMO)
    lider = args.lider or cfg.get("lider")
    if lider not in cfg["participantes"]:
        raise ErroSeminario("Líder da sessão desconhecido: %s (use gpt, grok ou deepseek)." % lider)
    justificativa = (args.justificativa_extra or "").strip()
    if extra > 0 and not justificativa:
        raise ErroSeminario("Para liberar extra é obrigatório informar --justificativa-extra '...'.")
    if extra > 0 and not (args.lider or cfg.get("lider")):
        raise ErroSeminario("Para liberar extra é obrigatório informar --lider <participante>.")
    if teto + extra > TETO_ABSOLUTO:
        raise ErroSeminario("Teto base + extra passa do teto absoluto de US$ %s." % TETO_ABSOLUTO)
    autorizado = extra_autorizado(args)
    if extra > autorizado:
        raise ErroSeminario("O extra inicial de US$ %s passa do extra autorizado para esta sessão (US$ %s, "
                            "--extra-autorizado-usd). Execução recusada." % (extra, autorizado))
    return teto, origem, extra, justificativa, lider


def extra_autorizado(args):
    """Teto do extra que o líder pode liberar nesta sessão: --extra-autorizado-usd X, com 0 <= X <= 1.00."""
    valor = getattr(args, "extra_autorizado_usd", None)
    if valor is None:
        return EXTRA_AUTORIZADO_PADRAO
    x = dec(valor, "--extra-autorizado-usd")
    if x < 0:
        raise ErroSeminario("--extra-autorizado-usd não pode ser negativo.")
    if x > EXTRA_MAXIMO:
        raise ErroSeminario("--extra-autorizado-usd não pode passar de US$ %s." % EXTRA_MAXIMO)
    return x


def verificar_revogada(cfg, pasta_sessao, mock, mock_status, testemunha=None):
    """Prova de revogação: só depois do fim da sessão, gravada no registro dela como evento de custo zero."""
    if not pasta_sessao:
        raise ErroSeminario("Informe --registro com a pasta da sessão encerrada.")
    if not os.path.isdir(pasta_sessao):
        raise ErroSeminario("Pasta da sessão não encontrada: %s" % pasta_sessao)
    registro = Registro(pasta_sessao, testemunha=testemunha)
    registros = registro.ler()
    if not any(r.get("tipo") == "fim" for r in registros):
        raise ErroSeminario("A verificação de revogação só pode ser feita depois do fim da sessão.")
    chave = os.environ.get(ENV_CHAVE, "")
    if not chave and not mock:
        raise ErroSeminario("Defina %s com a chave já revogada antes de verificar." % ENV_CHAVE)
    ds = cfg["deepseek"]
    validar_url_deepseek(ds.get("url"))
    corpo = {"model": ds["modelo"], "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1, "stream": False}
    corpo_bytes = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    ini = agora()
    if mock:
        status, texto, erro = mock_status, json.dumps({"error": {"message": "Authentication Fails (simulado)"}}), None
    else:
        status, texto, erro = _http_post(ds["url"], corpo_bytes, chave, 60)
    fim = agora()
    revogada = status == 401 and not erro
    evento = {
        "tipo": "verificacao_revogacao" if revogada else "revogacao_nao_comprovada",
        "inicio_utc": ini[0], "inicio_cuiaba": ini[1], "fim_utc": fim[0], "fim_cuiaba": fim[1],
        "requisicao_bruta": {"url": ds["url"], "metodo": "POST",
                             "cabecalhos": {"Content-Type": "application/json", "Authorization": "[REMOVIDO]"},
                             "corpo": corpo},
        "resposta_bruta": {"status": status, "corpo": texto, "erro": erro},
        "status_http": status, "revogada": revogada, "revogada_confirmada": revogada,
        "modo": "simulado" if mock else "real",
        "sha256": {"requisicao": sha256_texto(corpo_bytes.decode("utf-8")), "resposta": sha256_texto(texto or "")},
    }
    if revogada:
        evento.update({"custo_usd": 0, "custo_zero": True,
                       "observacao": "chamada com chave revogada: recusada com 401, sem custo e sem reserva de orçamento"})
    elif status == 200:
        evento.update({"nivel": "ALERTA", "chave_ativa": True, "custo_usd": "desconhecido",
                       "uso": "desconhecido", "observacao": "ALERTA: a chave ainda está ativa; uso e custo desconhecidos"})
    else:
        evento.update({"custo_usd": "desconhecido", "uso": "desconhecido",
                       "observacao": "revogação não comprovada: resposta diferente de 401 ou erro de rede; uso e custo desconhecidos"})
    registro.acrescentar(evento)
    if varrer_segredos(pasta_sessao):
        raise ErroSeminario("Valor de segredo encontrado no registro de revogação.")
    if status == 200:
        dizer("ALERTA: a chave do DeepSeek ainda está ATIVA (HTTP 200). Uso e custo desconhecidos. Revogue a chave no painel.")
    dizer("Verificação de revogação: HTTP %s -> %s" % (status, "chave REVOGADA confirmada (401)" if revogada
                                                    else "NÃO confirmada (esperado 401)"))
    dizer("Registro: %s" % os.path.join(pasta_sessao, "sessao.jsonl"))
    return 0 if revogada else 2


def _preparar_apos_inicio(self):
    if getattr(self, "_preparar_apos_inicio_ativo", False):
        return
    if getattr(self, "_preparar_apos_inicio", False):
        self._preparar_apos_inicio = False
        self.preparar_imagens()
        self.iniciar_mcp()


def _extra_autorizado_sessao(self):
    return Decimal(str(getattr(self, "extra_autorizado_usd", EXTRA_AUTORIZADO_PADRAO)))


def _vinculo_turno_lider(self, fala_n=None):
    """Sequência e hash do turno do líder ao qual a liberação fica ligada."""
    regs = self.registro.ler()
    alvo = None
    if fala_n is not None:
        alvo = next((r for r in regs if r.get("tipo") == "turno" and r.get("fala") == fala_n), None)
    if alvo is None:
        alvo = next((r for r in reversed(regs) if r.get("tipo") == "turno" and r.get("falante") == self.lider), None)
    if alvo is None:
        alvo = next((r for r in regs if r.get("tipo") == "inicio"), None)
    if alvo is None:
        return {"turno_lider_seq": None, "turno_lider_hash": None, "turno_lider_fala": None}
    return {"turno_lider_seq": alvo["seq"], "turno_lider_hash": alvo["hash"], "turno_lider_fala": alvo.get("fala")}


def _registrar_extra_liberado(self, origem, valor, justificativa, fala_n=None, rodada=None, lider=None):
    dados = {"tipo": "extra_liberado", "origem": origem, "lider": lider or self.lider,
             "valor_usd": str(valor), "justificativa": justificativa,
             "extra_autorizado_usd": str(_extra_autorizado_sessao(self))}
    if rodada is not None:
        dados["rodada"] = rodada
    if fala_n is not None:
        dados["fala_lider"] = fala_n
    dados.update(_vinculo_turno_lider(self, fala_n))
    dados["quando_utc"], dados["quando_cuiaba"] = agora()
    return self.registro.acrescentar(dados)


Seminario._extra_autorizado_sessao = _extra_autorizado_sessao
Seminario._vinculo_turno_lider = _vinculo_turno_lider
Seminario._registrar_extra_liberado = _registrar_extra_liberado


def _testemunha_de(args, cfg):
    return getattr(args, "testemunha", None) or (cfg or {}).get("testemunha_externa") or None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seminário ao vivo do SUPERLAB (GPT, Grok e DeepSeek).")
    ap.add_argument("comando", nargs="?", default="rodar", choices=["rodar", "verify-revoked", "verificar-registro"])
    ap.add_argument("--config", default=os.path.join(AQUI, "seminario_config.json"))
    ap.add_argument("--mock", action="store_true", help="simula os três participantes, sem rede")
    ap.add_argument("--teto-usd", default=None, help="teto base do DeepSeek nesta sessão (padrão 0.05; máximo 0.05)")
    ap.add_argument("--extra-usd", default=None, help="extra liberado pelo líder no início (máximo 1.00)")
    ap.add_argument("--lider", default=None, help="participante líder da sessão (gpt, grok ou deepseek)")
    ap.add_argument("--justificativa-extra", default=None, help="obrigatória quando o extra é maior que zero")
    ap.add_argument("--extra-autorizado-usd", default=None,
                    help="extra máximo que o líder pode liberar nesta sessão (0 a 1.00; padrão 1.00)")
    ap.add_argument("--testemunha", default=None,
                    help="arquivo de testemunha externa do registro, fora da pasta da sessão")
    ap.add_argument("--sem-testemunha", action="store_true",
                    help="permite rodar ao vivo sem testemunha externa (não recomendado)")
    ap.add_argument("--rodadas", type=int, default=None, help="número de rodadas definido pelo líder")
    ap.add_argument("--resumo-a-cada", type=int, default=None, help="líder escreve resumo parcial a cada N rodadas")
    ap.add_argument("--saida", default=None, help="pasta onde criar a pasta da sessão")
    ap.add_argument("--registro", default=None, help="pasta da sessão para verificar-registro")
    ap.add_argument("--simular-falha", default="", help="somente com --mock: participantes que falham, separados por vírgula")
    ap.add_argument("--mock-status", type=int, default=401, help="somente com --mock em verify-revoked")
    ap.add_argument("--modo", choices=["camara", "debate"], default=None, help="camara (padrão) ou debate")
    ap.add_argument("--camara", default=None, help="pasta da câmara (padrão: <perfil>/SUPERLAB-HORUS/camara/<sessao>)")
    ap.add_argument("--tempo-max-min", type=float, default=None, help="tempo máximo da câmara em minutos (padrão 60)")
    ap.add_argument("--max-turnos", type=int, default=None, help="máximo de turnos na câmara (padrão 30)")
    ap.add_argument("--missao", default=None, help="arquivo Markdown usado como MISSAO.md ao criar a câmara")
    ap.add_argument("--max-ferramentas-por-turno", type=int, default=None, help="máximo de ferramentas do DeepSeek por turno (padrão 15)")
    ap.add_argument("--imagens", nargs="+", default=None, help="imagens PNG, JPG, GIF ou WEBP para anexar à sessão")
    args = ap.parse_args(argv)
    args.simular_falha = [s.strip() for s in args.simular_falha.split(",") if s.strip()]
    if args.simular_falha and not args.mock:
        dizer("--simular-falha só vale com --mock.")
        return 2
    try:
        cfg = carregar_config(args.config)
        base = args.saida or os.path.join(AQUI, cfg.get("saida_dir", "sessoes"))
        if args.comando == "verificar-registro":
            if not args.registro:
                raise ErroSeminario("Informe --registro com a pasta da sessão.")
            ok, regs, motivo = Registro(args.registro, testemunha=_testemunha_de(args, cfg)).verificar()
            dizer("Registro %s: %s (%d registros)" % (args.registro, "ÍNTEGRO" if ok else "ADULTERADO", len(regs)))
            if not ok:
                dizer("Motivo: " + motivo)
            return 0 if ok else 3
        if args.comando == "verify-revoked":
            return verificar_revogada(cfg, args.registro, args.mock, args.mock_status, _testemunha_de(args, cfg))

        validar_precos(cfg)
        validar_niveis(cfg)
        for srv in _lista_mcp(cfg):
            for n in srv.get("env_vars", []) or []:
                if isinstance(n, str) and n not in (ENV_CHAVE, ENV_ZIP):
                    SEGREDOS_EXTRAS.add(n)
        teto, origem, extra, justificativa, lider = resolver_orcamento(cfg, args)
        rodadas = args.rodadas if args.rodadas is not None else int(cfg.get("rodadas", 3))
        if rodadas < 1:
            raise ErroSeminario("O número de rodadas precisa ser pelo menos 1.")
        resumo = args.resumo_a_cada if args.resumo_a_cada is not None else cfg.get("resumo_a_cada")
        if resumo is not None and int(resumo) < 1:
            raise ErroSeminario("--resumo-a-cada precisa ser pelo menos 1.")
        resumo = int(resumo) if resumo else None
        tem_testemunha = bool(_testemunha_de(args, cfg))
        if args.sem_testemunha and tem_testemunha:
            raise ErroSeminario("Use --testemunha ou --sem-testemunha, não os dois.")
        if not tem_testemunha and not args.mock:
            dizer("AVISO: nenhuma testemunha externa foi configurada. É fortemente recomendado usar --testemunha "
                  "<arquivo> nas sessões ao vivo; sem ela, uma reversão do registro pode não ser detectada.")
            if not args.sem_testemunha:
                raise ErroSeminario("Sessão ao vivo sem testemunha externa recusada. Informe --testemunha <arquivo> "
                                    "ou, para aceitar o risco, passe --sem-testemunha explicitamente.")
        elif not tem_testemunha:
            dizer("AVISO: sessão simulada sem testemunha externa. Nas sessões ao vivo, use --testemunha <arquivo>.")
        os.makedirs(base, exist_ok=True)
        pasta = os.path.join(base, ("simulado-" if args.mock else "aovivo-") + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        os.makedirs(pasta)
        testemunha = _testemunha_de(args, cfg)
        if testemunha:
            testemunha = os.path.join(os.path.dirname(os.path.abspath(testemunha)),
                                      os.path.basename(testemunha).replace("{sessao}", os.path.basename(pasta)))
        sem = Seminario(cfg, args, pasta, args.mock, lider)
        sem.registro = Registro(pasta, testemunha=testemunha)
        sem.extra_autorizado_usd = extra_autorizado(args)
        mf = args.max_ferramentas_por_turno if args.max_ferramentas_por_turno is not None else int(cfg.get("ferramentas", {}).get("max_ferramentas_por_turno", 15))
        if mf < 0:
            raise ErroSeminario("--max-ferramentas-por-turno não pode ser negativo.")
        sem.max_ferramentas = mf
        modo = args.modo or cfg.get("modo", "camara")
        try:
            return executar_sessao(sem, cfg, args, base, modo, teto, origem, extra, justificativa, rodadas, resumo, lider)
        finally:
            sem.encerrar_mcp()
            PRAZOS["sessao"] = None
            PRAZOS["turno"] = None
    except ErroSeminario as e:
        dizer("ERRO: %s" % e)
        return 2


def executar_sessao(sem, cfg, args, base, modo, teto, origem, extra, justificativa, rodadas, resumo, lider):
        pasta = sem.pasta
        if modo == "debate":
            sem._preparar_apos_inicio = True
            try:
                sem.executar(teto, origem, extra, justificativa, rodadas, resumo)
            finally:
                sem.encerrar_mcp()
        else:
            cfg_c = cfg.get("camara", {})
            nome_sessao = os.path.basename(pasta)
            if args.camara:
                camara = os.path.abspath(args.camara)
            else:
                camara = os.path.join(os.path.expanduser("~"), "SUPERLAB-HORUS", "camara", nome_sessao)
            proibidas = {os.path.abspath(os.sep), os.path.abspath(os.path.expanduser("~"))}
            if camara in proibidas:
                raise ErroSeminario("A câmara não pode ser a raiz do disco nem a pasta do perfil. Escolha uma pasta dedicada.")
            os.makedirs(camara, exist_ok=True)
            missao_path = os.path.join(camara, "MISSAO.md")
            if not os.path.exists(missao_path):
                if args.missao:
                    with open(args.missao, "r", encoding="utf-8") as f:
                        conteudo = f.read()
                else:
                    conteudo = MISSAO_PADRAO.format(tema=cfg["tema"], lider=("eleito por votação em cada rodada" if sem.eleicao_ativa else lider))
                with open(missao_path, "w", encoding="utf-8") as f:
                    f.write(conteudo)
            sem.modo = "camara"
            sem.camara = camara
            tempo = args.tempo_max_min if args.tempo_max_min is not None else float(cfg_c.get("tempo_max_min", 60))
            max_turnos = args.max_turnos if args.max_turnos is not None else int(cfg_c.get("max_turnos", 30))
            if tempo <= 0 or max_turnos < 1:
                raise ErroSeminario("Tempo máximo e máximo de turnos precisam ser positivos.")
            sem._preparar_apos_inicio = True
            try:
                sem.executar_camara(teto, origem, extra, justificativa, max_turnos, tempo, resumo)
            finally:
                sem.encerrar_mcp()
            produto = empacotar_produto(camara, pasta)
            registrar_links_ignorados(sem)
            dizer("Produto da câmara: %s" % produto)
        zip_info = exportar(pasta, sem.registro)
        dizer("Pasta da sessão: %s" % pasta)
        if modo != "debate":
            dizer("Câmara: %s" % sem.camara)
        dizer("Arquivos: sessao.jsonl, conversa-completa.md, manifest.json")
        dizer(zip_info)
        return 0



# ================================================================ MODO CÂMARA
import difflib
import zipfile

RE_SAIR = re.compile(r"^\s*SAIR_DA_CAMARA:\s*(.*?)\s*$")
IGNORAR_DIRS = {"__pycache__", ".git"}


def _part_camara_cfg(cfg, pid):
    return (cfg.get("camara", {}).get("participantes", {}) or {}).get(pid)


LINKS_IGNORADOS = set()


def eh_link_ou_juncao(caminho):
    """True para link simbólico ou junção (Windows), sem seguir o link."""
    try:
        st = os.lstat(caminho)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(st, "st_reparse_tag", 0):
        return True
    if os.name == "nt" and getattr(st, "st_file_attributes", 0) & 0x400:
        return True
    if hasattr(os.path, "isjunction"):
        try:
            if os.path.isjunction(caminho):
                return True
        except OSError:
            return True
    return False


def dentro_da_camara(camara, caminho):
    base = os.path.normcase(os.path.realpath(camara))
    real = os.path.normcase(os.path.realpath(caminho))
    return real == base or real.startswith(base.rstrip(os.sep) + os.sep)


def _filtrar_links(camara, raiz, nomes, ignorados):
    mantidos = []
    for n in sorted(nomes):
        c = os.path.join(raiz, n)
        if eh_link_ou_juncao(c) or not dentro_da_camara(camara, c):
            ignorados.append(os.path.relpath(c, camara).replace(os.sep, "/"))
            continue
        mantidos.append(n)
    return mantidos


def estado_camara(camara):
    """Árvore de arquivos com SHA-256 e conteúdo de texto (para diffs).

    Links simbólicos e junções nunca são seguidos: são pulados e anotados em LINKS_IGNORADOS.
    """
    estado = {}
    if eh_link_ou_juncao(camara):
        LINKS_IGNORADOS.add(".")
        return estado
    for raiz, dirs, arquivos in os.walk(camara, followlinks=False):
        ignorados = []
        dirs[:] = [d for d in _filtrar_links(camara, raiz, dirs, ignorados) if d not in IGNORAR_DIRS]
        arquivos = _filtrar_links(camara, raiz, arquivos, ignorados)
        LINKS_IGNORADOS.update(ignorados)
        for a in arquivos:
            caminho = os.path.join(raiz, a)
            rel = os.path.relpath(caminho, camara).replace(os.sep, "/")
            try:
                if eh_link_ou_juncao(caminho):
                    LINKS_IGNORADOS.add(rel)
                    continue
                fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
                with os.fdopen(fd, "rb") as f:
                    dados = f.read()
            except OSError:
                continue
            texto = None
            if b"\x00" not in dados[:4096] and len(dados) <= 400000:
                try:
                    texto = dados.decode("utf-8")
                except UnicodeDecodeError:
                    texto = None
            estado[rel] = {"sha256": hashlib.sha256(dados).hexdigest(), "bytes": len(dados), "texto": texto}
    return estado


def registrar_links_ignorados(sem):
    novos = sorted(LINKS_IGNORADOS - getattr(sem, "_links_registrados", set()))
    if not novos:
        return
    sem._links_registrados = getattr(sem, "_links_registrados", set()) | set(novos)
    sem.registro.acrescentar({"tipo": "link_ignorado", "caminhos": novos,
                              "motivo": "link simbólico ou junção, ou caminho real fora da câmara; não seguido",
                              "quando_utc": agora()[0], "quando_cuiaba": agora()[1]})
    dizer("   [câmara] links simbólicos/junções ignorados (não seguidos): " + ", ".join(novos))


def arvore_publica(estado):
    return [{"arquivo": k, "sha256": v["sha256"], "bytes": v["bytes"]} for k, v in sorted(estado.items())]


def diff_estados(antes, depois, limite_chars):
    mudancas = []
    partes = []
    for nome in sorted(set(antes) | set(depois)):
        a = antes.get(nome)
        d = depois.get(nome)
        if a and d and a["sha256"] == d["sha256"]:
            continue
        if not a:
            tipo = "criado"
        elif not d:
            tipo = "apagado"
        else:
            tipo = "alterado"
        mudancas.append({"arquivo": nome, "mudanca": tipo,
                         "sha256_antes": a["sha256"] if a else None,
                         "sha256_depois": d["sha256"] if d else None})
        if (a and a["texto"] is None and a) or (d and d["texto"] is None):
            partes.append("--- %s (%s, binário ou grande demais para diff)\n" % (nome, tipo))
            continue
        la = (a["texto"] if a else "").splitlines(keepends=True)
        ld = (d["texto"] if d else "").splitlines(keepends=True)
        partes.append("".join(difflib.unified_diff(la, ld, fromfile="antes/" + nome, tofile="depois/" + nome)))
    texto = "\n".join(partes)
    truncado = False
    if len(texto) > limite_chars:
        texto = texto[:limite_chars] + "\n[DIFF TRUNCADO em %d caracteres]\n" % limite_chars
        truncado = True
    return mudancas, texto, truncado


def mock_editar_camara(pid, camara, n):
    """Simula um agente que trabalha na câmara: cria ou altera arquivos."""
    if not camara:
        return
    if pid == "gpt":
        with open(os.path.join(camara, "plugin_deepseek.py"), "a", encoding="utf-8") as f:
            f.write("# [SIMULADO] contribuição do GPT na fala %d\ndef reservar_%d():\n    return 'reserva antes do envio'\n" % (n, n))
    elif pid == "grok":
        with open(os.path.join(camara, "TESTES.md"), "a", encoding="utf-8") as f:
            f.write("- [SIMULADO] Grok revisou e propôs teste na fala %d\n" % n)
    saida = os.environ.get("SEMINARIO_MOCK_SAIDA_TURNO")
    if saida and str(n) == os.environ.get("SEMINARIO_MOCK_SAIDA_FALA", ""):
        with open(os.path.join(camara, "DECISAO_LIDER.txt"), "w", encoding="utf-8") as f:
            f.write(saida + "\n")


def _texto_arquivos_recentes(camara, mudancas):
    textos = []
    for m in mudancas:
        if m["mudanca"] == "apagado":
            continue
        caminho = os.path.join(camara, m["arquivo"])
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                textos.append(f.read())
        except Exception:
            pass
    return "\n".join(textos)


def executar_camara(self, teto_base, origem_teto, extra_inicial, justificativa_extra, max_turnos, tempo_max_min, resumo_a_cada):
    cfg_c = self.cfg.get("camara", {})
    camara = self.camara
    limite_diff = int(cfg_c.get("limite_diff_chars", 20000))
    limite_snapshot = int(cfg_c.get("snapshot_deepseek_chars", 20000))
    cfg_ds = self.cfg["deepseek"]
    precos = cfg_ds["precos"]
    self.orcamento = Orcamento(self.registro, teto_base, precos["entrada_sem_cache_por_milhao"],
                               precos["saida_por_milhao"], cfg_ds["max_tokens"])
    self.rodadas = max_turnos
    ordem = list(self.cfg["ordem"])
    ini_utc, ini_cuiaba = agora()
    inicio_relogio = time.monotonic()
    PRAZOS["sessao"] = inicio_relogio + float(tempo_max_min) * 60.0
    self.registro.acrescentar({
        "tipo": "inicio", "versao": VERSAO, "modo": "camara", "simulacao": self.mock,
        "testemunha_externa": bool(self.registro.testemunha),
        "tema": self.cfg["tema"], "lider": self.lider, "ordem": ordem,
        "max_turnos": max_turnos, "tempo_max_min": tempo_max_min, "camara": camara,
        "resumo_a_cada": resumo_a_cada,
        "teto_base_usd_deepseek": str(teto_base), "origem_teto": origem_teto,
        "teto_absoluto_usd": str(TETO_ABSOLUTO), "extra_maximo_usd": str(EXTRA_MAXIMO),
        "extra_autorizado_usd": str(self._extra_autorizado_sessao()),
        "max_tokens_deepseek": cfg_ds["max_tokens"], "precos": precos,
        "inicio_utc": ini_utc, "inicio_cuiaba": ini_cuiaba,
    })
    _preparar_apos_inicio(self)
    if extra_inicial > 0 and self.eleicao_ativa:
        self.extra_inicial_pendente = {"extra": extra_inicial, "justificativa": justificativa_extra, "lider": self.lider}
    elif extra_inicial > 0:
        self._registrar_extra_liberado("início da sessão", extra_inicial, justificativa_extra)
    teto_ef, extra = self.orcamento.teto_efetivo()
    dizer("=" * 70)
    dizer("CÂMARA DO TEMPO — SUPERTEST AO VIVO DO SUPERLAB (%s)" % ("MODO SIMULADO, sem rede" if self.mock else "AO VIVO"))
    dizer("Câmara: %s" % camara)
    dizer("Tema: %s" % self.cfg["tema"])
    dizer("Líder da sessão: %s | Ordem: %s | Máximo de turnos: %d | Tempo máximo: %s min"
          % (("a eleger" if self.eleicao_ativa else self.lider), " -> ".join(ordem), max_turnos, tempo_max_min))
    dizer("Teto base do DeepSeek nesta sessão: US$ %s (origem: %s)" % (teto_base, origem_teto))
    dizer("Teto efetivo do DeepSeek: US$ %s | extra liberado: US$ %s | teto absoluto fixo: US$ %s"
          % (teto_ef, extra, TETO_ABSOLUTO))
    dizer("Extra autorizado nesta sessão (o líder decide até este valor): US$ %s" % self._extra_autorizado_sessao())
    if extra_inicial > 0 and self.eleicao_ativa:
        dizer("Extra inicial de US$ %s aguardando a eleição do líder (indicado: %s)." % (extra_inicial, self.lider))
    elif extra_inicial > 0:
        dizer("EXTRA LIBERADO pelo líder %s no início: US$ %s | %s" % (self.lider, extra_inicial, justificativa_extra))
    dizer("=" * 70)

    with open(os.path.join(camara, "MISSAO.md"), "r", encoding="utf-8") as f:
        missao = f.read()
    mod = self.cfg["moderador"]
    abertura = ("A câmara foi fechada. Missão:\n\n" + missao.strip() +
                "\n\nTodos os participantes podem usar ferramentas. Os participantes entram e só saem com um resultado. O líder (%s) encerra escrevendo "
                "SAIR_DA_CAMARA: <motivo>. Limites: orçamento do DeepSeek, %s minutos e %d turnos."
                % (("a eleger pelos participantes" if self.eleicao_ativa else self.lider), tempo_max_min, max_turnos))
    self.falas.append({"n": 1, "rodada": 0, "pid": "moderador", "nome": mod["nome"], "texto": abertura,
                       "status": "OK", "tipo_fala": "abertura"})
    self.registro.acrescentar({
        "tipo": "turno", "fala": 1, "tipo_fala": "abertura", "rodada": 0, "falante": "moderador",
        "nome": mod["nome"], "status": "OK", "erro": "",
        "inicio_utc": ini_utc, "fim_utc": ini_utc, "inicio_cuiaba": ini_cuiaba, "fim_cuiaba": ini_cuiaba,
        "prompt_enviado": "", "saida_bruta": abertura, "texto": abertura, "codigo_saida": None, "stderr": "",
        "requisicao_bruta": None, "resposta_bruta": None,
        "sha256": {"prompt_enviado": sha256_texto(""), "saida_bruta": sha256_texto(abertura),
                   "stderr": sha256_texto(""), "requisicao_bruta": None, "resposta_bruta": None},
    })
    dizer("\n--- %s ---" % mod["nome"])
    dizer(abertura)

    estado_anterior = estado_camara(camara)
    self.registro.acrescentar({"tipo": "camara_estado_inicial", "arvore": arvore_publica(estado_anterior),
                               "quando_utc": agora()[0], "quando_cuiaba": agora()[1]})
    registrar_links_ignorados(self)
    historico_diffs = []  # (fala, pid, mudancas, diff, teste)
    ultimo_turno_deepseek = 0
    motivo_saida = None
    turno = 0
    rodada = 1
    self.limite_turnos_fixo = max_turnos
    if self.eleicao_ativa:
        eleger(self, 1)
    votar_antes_da_proxima = False
    while True:
        if self.eleicao_ativa and getattr(self, "eleicao_bloqueada_orcamento", False):
            motivo_saida = "orçamento do DeepSeek esgotado durante a eleição (sem extra liberado pelo líder)"
            dizer("\n>>> Parada por orçamento: %s" % motivo_saida)
            break
        if turno >= max_turnos:
            motivo_saida = "limite de turnos atingido (%d)" % max_turnos
            break
        definidas = getattr(self, "rodadas_definidas", None)
        if definidas and turno >= definidas * len(ordem):
            motivo_saida = "número de rodadas definido pelo líder atingido (%d)" % definidas
            break
        if votar_antes_da_proxima:
            votar_antes_da_proxima = False
            if (time.monotonic() - inicio_relogio) / 60.0 >= float(tempo_max_min):
                motivo_saida = "tempo máximo atingido (%s min)" % tempo_max_min
                break
            eleger(self, turno // len(ordem) + 1)
            if getattr(self, "eleicao_bloqueada_orcamento", False):
                motivo_saida = "orçamento do DeepSeek esgotado durante a eleição (sem extra liberado pelo líder)"
                dizer("\n>>> Parada por orçamento: %s" % motivo_saida)
                break
            if (time.monotonic() - inicio_relogio) / 60.0 >= float(tempo_max_min):
                motivo_saida = "tempo máximo atingido (%s min)" % tempo_max_min
                break
        if (time.monotonic() - inicio_relogio) / 60.0 >= float(tempo_max_min):
            motivo_saida = "tempo máximo atingido (%s min)" % tempo_max_min
            break
        pid = ordem[turno % len(ordem)]
        rodada = turno // len(ordem) + 1
        turno += 1
        antes = estado_camara(camara)
        self.registro.acrescentar({
            "tipo": "camara_antes_turno", "turno": turno, "participante": pid,
            "arvore": arvore_publica(antes), "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
        })
        self.contexto_camara = self._contexto_camara(pid, missao, antes, historico_diffs, ultimo_turno_deepseek,
                                                     limite_snapshot, turno, max_turnos)
        fala = self.turno(pid, rodada)
        teste = self._rodar_teste(camara, cfg_c)
        depois = estado_camara(camara)
        mudancas, diff, trunc = diff_estados(antes, depois, limite_diff)
        historico_diffs.append({"fala": fala["n"], "pid": pid, "mudancas": mudancas, "diff": diff, "teste": teste})
        self.registro.acrescentar({
            "tipo": "camara_depois_turno", "turno": turno, "fala": fala["n"], "participante": pid,
            "arvore": arvore_publica(depois), "mudancas": mudancas, "diff": diff, "diff_truncado": trunc,
            "diff_sha256": sha256_texto(diff), "teste": teste,
            "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
        })
        registrar_links_ignorados(self)
        if pid == "deepseek" and fala["status"] != "OK" and "orçamento insuficiente" in (fala["texto"] or ""):
            motivo_saida = "orçamento do DeepSeek esgotado (teto efetivo atingido e sem extra liberado pelo líder)"
            dizer("\n>>> Parada por orçamento: %s" % motivo_saida)
            break
        if mudancas:
            dizer("   [câmara] alterações neste turno: " + ", ".join("%s (%s)" % (m["arquivo"], m["mudanca"]) for m in mudancas))
        else:
            dizer("   [câmara] nenhuma alteração de arquivo neste turno")
        if teste:
            dizer("   [câmara] teste: código %s" % teste.get("codigo"))
        if pid == "deepseek":
            ultimo_turno_deepseek = len(historico_diffs)
        # sinal de saída do líder: na fala ou em arquivo da câmara
        if self.lider == pid or True:
            candidatos = []
            if fala["pid"] == self.lider and fala["status"] == "OK":
                candidatos.append(fala["texto"])
            for m in mudancas:
                if m["mudanca"] != "apagado":
                    try:
                        with open(os.path.join(camara, m["arquivo"]), "r", encoding="utf-8") as f:
                            candidatos.append(f.read())
                    except Exception:
                        pass
            achou = None
            if fala["pid"] == self.lider or any(True for _ in mudancas):
                for c in candidatos:
                    for linha in c.splitlines():
                        mm = RE_SAIR.match(linha)
                        if mm:
                            achou = mm.group(1) or "sem motivo informado"
            # só o líder pode encerrar: se o sinal veio de arquivo, exigir que o turno seja do líder
            if achou is not None and fala["pid"] == self.lider:
                motivo_saida = "o líder %s encerrou: %s" % (self.lider, achou)
                self.registro.acrescentar({"tipo": "saida_da_camara", "lider": self.lider, "motivo": achou,
                                           "turno": turno, "quando_utc": agora()[0], "quando_cuiaba": agora()[1]})
                dizer("\n>>> SAIR_DA_CAMARA pelo líder %s: %s" % (self.lider, achou))
                break
            elif achou is not None:
                dizer("   (sinal SAIR_DA_CAMARA ignorado: só o líder %s pode encerrar)" % self.lider)
        if turno % len(ordem) == 0 and self.eleicao_ativa:
            votar_antes_da_proxima = True
        if turno % len(ordem) == 0 and resumo_a_cada and rodada % resumo_a_cada == 0:
            self.contexto_camara = self._contexto_camara(self.lider, missao, depois, historico_diffs,
                                                         ultimo_turno_deepseek, limite_snapshot, turno, max_turnos)
            self.turno(self.lider, rodada, tipo_fala="resumo")

    registros = self.registro.ler()
    est = Orcamento.estado(registros)
    teto_ef, extra = self.orcamento.teto_efetivo(registros)
    fim_utc, fim_cuiaba = agora()
    falhas = [f["nome"] for f in self.falas if f["status"] != "OK"]
    final = estado_camara(camara)
    self.registro.acrescentar({
        "tipo": "fim", "fim_utc": fim_utc, "fim_cuiaba": fim_cuiaba, "motivo_saida": motivo_saida,
        "turnos": turno,
        "teto_base_usd_deepseek": str(teto_base), "extra_liberado_total_usd": str(extra),
        "teto_efetivo_usd_deepseek": str(teto_ef),
        "deepseek_custo_real_usd": str(est["custo_real"]),
        "deepseek_total_reservado_usd": str(est["reservado_total"]),
        "deepseek_comprometido_usd": str(est["comprometido"]),
        "deepseek_reservas_abertas": est["reservas_abertas"],
        "deepseek_chamadas_reservadas": est["chamadas"],
        "falas": len(self.falas), "falhas": falhas,
        "camara_final": arvore_publica(final),
    })
    registrar_links_ignorados(self)
    dizer("\n" + "=" * 70)
    dizer("SAÍDA DA CÂMARA: %s" % motivo_saida)
    dizer("Teto efetivo do DeepSeek: US$ %s (base US$ %s + extra US$ %s)" % (teto_ef, teto_base, extra))
    dizer("DeepSeek: custo real US$ %s | total reservado US$ %s | reservas em aberto (contadas): %d"
          % (est["custo_real"], est["reservado_total"], est["reservas_abertas"]))
    if falhas:
        dizer("Turnos com FALHOU: " + ", ".join(falhas))
    return est


def _contexto_camara(self, pid, missao, estado, historico, ultimo_ds, limite, turno, max_turnos):
    arvore = "\n".join("%s  sha256=%s  %d bytes" % (a["arquivo"], a["sha256"][:16], a["bytes"])
                       for a in arvore_publica(estado)) or "(câmara vazia)"
    partes = ["MISSÃO (MISSAO.md):\n" + missao.strip(), "ÁRVORE ATUAL DA CÂMARA:\n" + arvore]
    if pid == "deepseek":
        recentes = historico[ultimo_ds:]
        if recentes:
            blocos = []
            for h in recentes:
                t = ""
                if h["teste"]:
                    t = "\nTeste (código %s):\n%s\n%s" % (h["teste"].get("codigo"), h["teste"].get("stdout", ""), h["teste"].get("stderr", ""))
                blocos.append("Após a fala %d (%s):\n%s%s" % (h["fala"], h["pid"], h["diff"] or "(sem alterações)", t))
            partes.append("MUDANÇAS E TESTES DESDE O SEU ÚLTIMO TURNO:\n" + "\n\n".join(blocos))
        else:
            partes.append("MUDANÇAS DESDE O SEU ÚLTIMO TURNO: nenhuma.")
    elif historico:
        h = historico[-1]
        partes.append("MUDANÇAS NO TURNO ANTERIOR (fala %d, %s):\n%s" % (h["fala"], h["pid"], h["diff"] or "(sem alterações)"))
    texto = "\n\n".join(partes)
    if len(texto) > limite:
        texto = texto[:limite] + "\n[INSTANTÂNEO DA CÂMARA TRUNCADO em %d caracteres]" % limite
        self.registro.acrescentar({"tipo": "snapshot_truncado", "participante": pid, "turno": turno,
                                   "limite_chars": limite, "quando_utc": agora()[0], "quando_cuiaba": agora()[1]})
    texto += ("\n\nTurno %d de no máximo %d. Você está dentro da câmara (%s). "
              "Trabalhe nos arquivos da câmara e explique na sua fala o que fez e por quê." % (turno, max_turnos, self.camara))
    return texto


def _rodar_teste(self, camara, cfg_c):
    cmd = cfg_c.get("comando_teste")
    if not cmd:
        return None
    if self.mock:
        return {"comando": cmd, "codigo": None, "stdout": "", "stderr": "",
                "simulado": True, "observacao": "[SIMULADO] comando de teste não executado no modo simulado"}
    ambiente = _ambiente_limpo()
    tempo = limitar_timeout(cfg_c.get("timeout_teste_s", 120))
    if tempo <= 0:
        return {"comando": cmd, "codigo": None, "stdout": "", "stderr": "prazo da sessão esgotado"}
    try:
        p = subprocess.run(cmd, cwd=camara, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding="utf-8", errors="replace", timeout=tempo,
                           env=ambiente)
        return {"comando": cmd, "codigo": p.returncode, "stdout": p.stdout[-8000:], "stderr": p.stderr[-8000:]}
    except subprocess.TimeoutExpired:
        return {"comando": cmd, "codigo": None, "stdout": "", "stderr": "tempo esgotado"}
    except OSError as e:
        return {"comando": cmd, "codigo": None, "stdout": "", "stderr": str(e)}


def _part_camara(self, pid, part):
    extra = _part_camara_cfg(self.cfg, pid)
    if not extra:
        return part
    novo = dict(part)
    novo.update(extra)
    return novo


Seminario.executar_camara = executar_camara
Seminario._contexto_camara = _contexto_camara
Seminario._rodar_teste = _rodar_teste
Seminario._part_camara = _part_camara


def empacotar_produto(camara, pasta):
    """Empacota a câmara sem seguir links simbólicos nem junções (pulados e anotados em LINKS_IGNORADOS)."""
    destino = os.path.join(pasta, "produto-camara.zip")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        if eh_link_ou_juncao(camara):
            LINKS_IGNORADOS.add(".")
            return destino
        for raiz, dirs, arquivos in os.walk(camara, followlinks=False):
            ignorados = []
            dirs[:] = [d for d in _filtrar_links(camara, raiz, dirs, ignorados) if d not in IGNORAR_DIRS]
            arquivos = _filtrar_links(camara, raiz, arquivos, ignorados)
            LINKS_IGNORADOS.update(ignorados)
            for a in arquivos:
                caminho = os.path.join(raiz, a)
                if eh_link_ou_juncao(caminho) or not dentro_da_camara(camara, caminho):
                    LINKS_IGNORADOS.add(os.path.relpath(caminho, camara).replace(os.sep, "/"))
                    continue
                z.write(caminho, os.path.relpath(caminho, camara))
    return destino


MISSAO_PADRAO = """# MISSÃO DA CÂMARA

## Objetivo
{tema}

Os três participantes (GPT, Grok e DeepSeek) trabalham juntos dentro desta câmara até produzir um resultado.
Todos podem usar ferramentas: GPT e Grok pelos seus próprios CLIs, e DeepSeek pelas ferramentas executar_comando,
ler_arquivo, escrever_arquivo, listar_arquivos, buscar_web e abrir_url, sempre dentro desta pasta.

## Critérios de aceite
1. O resultado fica em arquivos dentro desta câmara, com um README explicando como usar.
2. Há testes que podem ser executados e passam.
3. Nenhum segredo, chave, senha ou dado de saúde é gravado aqui.
4. As decisões e divergências ficam registradas na conversa da sessão.

## Regras
- Trabalhem só dentro desta pasta.
- Usem apenas dados sintéticos ou públicos.
- O líder ({lider}) encerra a sessão escrevendo, numa fala ou num arquivo: SAIR_DA_CAMARA: <motivo>
- O líder pode liberar a verba extra do DeepSeek escrevendo: LIBERAR_EXTRA: <valor> | <justificativa>
"""


# ================================================================ FERRAMENTAS DO DEEPSEEK
import html as _html
from html.parser import HTMLParser


class _ExtratorTexto(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []
        self.pular = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.pular += 1
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "pre"):
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.pular:
            self.pular -= 1

    def handle_data(self, data):
        if not self.pular:
            self.partes.append(data)


def extrair_texto(bruto):
    p = _ExtratorTexto()
    try:
        p.feed(bruto)
    except Exception:
        return bruto
    texto = "".join(p.partes)
    linhas = [l.strip() for l in texto.splitlines()]
    return "\n".join(l for l in linhas if l)


def caminho_na_camara(camara, caminho):
    if not isinstance(caminho, str) or not caminho.strip():
        raise ErroSeminario("caminho vazio")
    base = os.path.realpath(camara)
    alvo = caminho if os.path.isabs(caminho) else os.path.join(base, caminho)
    real = os.path.realpath(alvo)
    b = os.path.normcase(base)
    r = os.path.normcase(real)
    if r != b and not r.startswith(b.rstrip(os.sep) + os.sep):
        raise ErroSeminario("RECUSADO: o caminho '%s' sai da pasta da câmara" % caminho)
    return real


FERRAMENTAS_DEEPSEEK = [
    {"type": "function", "function": {"name": "executar_comando",
        "description": "Executa um comando dentro da pasta da câmara (PowerShell no Windows, sh nos demais) e devolve stdout, stderr e código de saída.",
        "parameters": {"type": "object", "properties": {"comando": {"type": "string"}}, "required": ["comando"]}}},
    {"type": "function", "function": {"name": "ler_arquivo",
        "description": "Lê um arquivo de texto dentro da câmara.",
        "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}}, "required": ["caminho"]}}},
    {"type": "function", "function": {"name": "escrever_arquivo",
        "description": "Escreve (ou acrescenta) um arquivo de texto dentro da câmara.",
        "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}, "conteudo": {"type": "string"},
                                                        "acrescentar": {"type": "boolean"}}, "required": ["caminho", "conteudo"]}}},
    {"type": "function", "function": {"name": "listar_arquivos",
        "description": "Lista os arquivos da câmara, opcionalmente a partir de uma subpasta.",
        "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "buscar_web",
        "description": "Pesquisa na web e devolve o texto dos resultados.",
        "parameters": {"type": "object", "properties": {"consulta": {"type": "string"}}, "required": ["consulta"]}}},
    {"type": "function", "function": {"name": "abrir_url",
        "description": "Abre uma URL http/https e devolve o texto da página.",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
]


def _ip_bloqueado(ip):
    try:
        addr = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        elif getattr(addr, "sixtofour", None) is not None:
            addr = addr.sixtofour
    if (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
            or addr.is_reserved or addr.is_unspecified):
        return True
    if str(addr) in ("169.254.169.254", "100.100.100.200"):
        return True
    # Faixas que o ipaddress pode classificar como globais, mas são internas ou de metadados.
    for rede in ("100.64.0.0/10", "192.0.0.0/24", "198.18.0.0/15", "fd00:ec2::254/128"):
        r = ipaddress.ip_network(rede)
        if addr.version == r.version and addr in r:
            return True
    return False


def _resolver_destino(url):
    """Valida esquema e resolve o host; devolve (partes, ip) ou levanta ErroSeminario."""
    try:
        partes = urllib.parse.urlsplit(url)
        porta = partes.port
    except ValueError:
        raise ErroSeminario("RECUSADO: URL inválida")
    if partes.scheme.lower() not in ("http", "https"):
        raise ErroSeminario("RECUSADO: só são aceitas URLs http:// ou https://")
    host = partes.hostname
    if not host:
        raise ErroSeminario("RECUSADO: URL sem host")
    if partes.username or partes.password:
        raise ErroSeminario("RECUSADO: URL com credenciais")
    porta = porta or (443 if partes.scheme.lower() == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise ErroSeminario("Falha ao resolver %s: %s" % (host, e))
    ips = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    if not ips:
        raise ErroSeminario("Falha ao resolver %s" % host)
    bloqueados = [ip for ip in ips if _ip_bloqueado(ip)]
    if bloqueados:
        raise ErroSeminario("RECUSADO: %s resolve para endereço interno, local ou de metadados (%s)"
                            % (host, ", ".join(bloqueados)))
    return partes, ips[0], porta


def _buscar_fixado(partes, ip, porta, timeout, limite_bytes):
    """Conecta diretamente ao IP já validado (evita nova resolução e rebinding de DNS)."""
    https = partes.scheme.lower() == "https"
    host = partes.hostname
    caminho = urllib.parse.urlunsplit(("", "", partes.path or "/", partes.query, ""))
    if https:
        conn = http.client.HTTPSConnection(host, porta, timeout=timeout, context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(host, porta, timeout=timeout)
    try:
        bruto = socket.create_connection((ip, porta), timeout=timeout)
        if https:
            conn.sock = conn._context.wrap_socket(bruto, server_hostname=host)
        else:
            conn.sock = bruto
        conn.request("GET", caminho, headers={"User-Agent": "Mozilla/5.0 (seminario-superlab)",
                                              "Accept": "*/*", "Connection": "close"})
        resp = conn.getresponse()
        dados = resp.read(limite_bytes)
        return resp.status, resp.getheader("Location"), resp.getheader("Content-Type", "") or "", dados
    finally:
        conn.close()


def _http_get(url, timeout, limite_bytes=2000000):
    """GET somente http/https, com o host resolvido e validado antes de conectar e em cada redirecionamento."""
    timeout = limitar_timeout(timeout)
    if timeout <= 0:
        return "RECUSADO: prazo da sessão ou do turno esgotado antes do acesso à web"
    atual = str(url)
    limite_final = time.monotonic() + timeout
    try:
        for salto in range(MAX_REDIRECIONAMENTOS + 1):
            partes, ip, porta = _resolver_destino(atual)
            restante = min(timeout, limite_final - time.monotonic())
            if restante <= 0:
                return "Falha ao abrir %s: tempo esgotado" % atual
            status, local, tipo, dados = _buscar_fixado(partes, ip, porta, restante, limite_bytes)
            if status in (301, 302, 303, 307, 308) and local:
                if salto >= MAX_REDIRECIONAMENTOS:
                    return "RECUSADO: mais de %d redirecionamentos a partir de %s" % (MAX_REDIRECIONAMENTOS, url)
                atual = urllib.parse.urljoin(atual, local)
                continue
            if status >= 400:
                return "HTTP %s ao abrir %s" % (status, atual)
            texto = dados.decode("utf-8", errors="replace")
            if "html" in tipo.lower() or "<html" in texto[:2000].lower():
                texto = extrair_texto(texto)
            return texto
    except ErroSeminario as e:
        return str(e)
    except Exception as e:
        return "Falha ao abrir %s: %s: %s" % (atual, type(e).__name__, e)
    return "RECUSADO: redirecionamentos demais"


def executar_ferramenta(nome, args, camara, cfg_f, mock=False):
    limite = int(cfg_f.get("limite_saida_ferramenta_chars", 8000))
    try:
        if nome == "executar_comando":
            comando = str(args.get("comando", ""))
            if mock:
                return "[SIMULADO] comando não executado no modo simulado: %s" % comando
            tempo = limitar_timeout(cfg_f.get("timeout_comando_s", 120))
            if tempo <= 0:
                return "RECUSADO: prazo da sessão ou do turno esgotado antes do comando"
            if os.name == "nt":
                cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando]
            else:
                cmd = ["sh", "-c", comando]
            ambiente = _ambiente_limpo()
            ambiente["PYTHONIOENCODING"] = "utf-8"
            try:
                p = subprocess.run(cmd, cwd=camara, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   encoding="utf-8", errors="replace", env=ambiente,
                                   timeout=tempo)
                saida = "código de saída: %s\n--- stdout ---\n%s\n--- stderr ---\n%s" % (p.returncode, p.stdout, p.stderr)
            except subprocess.TimeoutExpired as e:
                saida = "tempo esgotado\n--- stdout ---\n%s\n--- stderr ---\n%s" % (e.stdout or "", e.stderr or "")
        elif nome == "ler_arquivo":
            alvo = caminho_na_camara(camara, args.get("caminho"))
            with open(alvo, "r", encoding="utf-8", errors="replace") as f:
                saida = f.read()
        elif nome == "escrever_arquivo":
            alvo = caminho_na_camara(camara, args.get("caminho"))
            os.makedirs(os.path.dirname(alvo), exist_ok=True)
            with open(alvo, "a" if args.get("acrescentar") else "w", encoding="utf-8", newline="\n") as f:
                f.write(str(args.get("conteudo", "")))
            saida = "gravado: %s (%d caracteres)" % (os.path.relpath(alvo, os.path.realpath(camara)), len(str(args.get("conteudo", ""))))
        elif nome == "listar_arquivos":
            alvo = caminho_na_camara(camara, args.get("caminho") or ".")
            itens = []
            for raiz, dirs, arquivos in os.walk(alvo, followlinks=False):
                ignorados = []
                dirs[:] = [d for d in _filtrar_links(camara, raiz, dirs, ignorados) if d not in IGNORAR_DIRS]
                arquivos = _filtrar_links(camara, raiz, arquivos, ignorados)
                LINKS_IGNORADOS.update(ignorados)
                for a in arquivos:
                    c = os.path.join(raiz, a)
                    itens.append("%s (%d bytes)" % (os.path.relpath(c, os.path.realpath(camara)).replace(os.sep, "/"), os.lstat(c).st_size))
            if ignorados or LINKS_IGNORADOS:
                pass
            saida = "\n".join(itens) or "(vazio)"
        elif nome == "buscar_web":
            if mock:
                saida = "[SIMULADO] resultados de busca para: %s" % args.get("consulta", "")
            else:
                modelo = cfg_f.get("url_busca", "https://html.duckduckgo.com/html/?q={consulta}")
                saida = _http_get(modelo.replace("{consulta}", urllib.parse.quote(str(args.get("consulta", "")))),
                                  float(cfg_f.get("timeout_web_s", 30)))
        elif nome == "abrir_url":
            if mock:
                saida = "[SIMULADO] conteúdo de %s" % args.get("url", "")
            else:
                saida = _http_get(str(args.get("url", "")), float(cfg_f.get("timeout_web_s", 30)))
        else:
            saida = "ferramenta desconhecida: %s" % nome
    except ErroSeminario as e:
        saida = str(e)
    except Exception as e:
        saida = "erro na ferramenta %s: %s: %s" % (nome, type(e).__name__, e)
    if len(saida) > limite:
        saida = saida[:limite] + "\n[SAÍDA TRUNCADA em %d caracteres]" % limite
    return saida


def _turno_deepseek_ferramentas(self, part, prompt, timeout, rodada):
    """Turno do DeepSeek com ferramentas, executadas pelo orquestrador dentro da câmara."""
    cfg_ds = _cfg_ds_ativa(self)
    cfg_f = self.cfg.get("ferramentas", {})
    papel = part["papel"]
    if self.modo == "camara":
        papel = ((self.cfg.get("camara", {}).get("participantes", {}) or {}).get("deepseek") or {}).get("papel") or papel
    mensagens = [{"role": "system", "content": papel}, {"role": "user", "content": prompt}]
    chave = os.environ.get(ENV_CHAVE, "")
    max_f = int(self.max_ferramentas)
    usadas = 0
    fala_n = len(self.falas) + 1
    chamadas = []
    res_final = None
    rodada_api = 0
    while True:
        rodada_api += 1
        corpo = {"model": cfg_ds["modelo"], "messages": mensagens, "max_tokens": int(cfg_ds["max_tokens"]), "stream": False}
        if usadas < max_f:
            if self.modo == "camara":
                corpo["tools"] = list(FERRAMENTAS_DEEPSEEK) + list(getattr(self, "mcp_definicoes", []))
            else:
                corpo["tools"] = list(getattr(self, "mcp_definicoes", []))
            corpo["tool_choice"] = "auto"
        corpo.update(cfg_ds.get("_parametros") or {})
        corpo_bytes = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        res = Resultado()
        res.requisicao = {"url": cfg_ds["url"], "metodo": "POST",
                          "cabecalhos": {"Content-Type": "application/json", "Accept": "application/json",
                                         "Authorization": "[REMOVIDO]"},
                          "corpo": corpo}
        self.contador_chamadas += 1
        chamada = "ds-%03d" % self.contador_chamadas
        cabe, _, _, _ = self.orcamento.cabe(corpo_bytes)
        if not cabe:
            self._tentar_extra_meio_sessao(rodada)
        ok, pior, est, teto = self.orcamento.reservar(chamada, corpo_bytes, "rodada %d, etapa %d" % (rodada, rodada_api))
        if not ok:
            res.erro = ("orçamento insuficiente: pior caso US$ %s + comprometido US$ %s passa do teto efetivo US$ %s; "
                        "nada foi enviado" % (pior, est["comprometido"], teto))
            res.requisicao["enviada"] = False
            dizer("   (DeepSeek bloqueado pelo teto antes do envio)")
            if res_final is not None and res_final.ok:
                res_final.texto += "\n[Turno interrompido: orçamento insuficiente para continuar as ferramentas.]"
                return res_final, {"chamadas": chamadas, "ferramentas_usadas": usadas, "interrompido": res.erro}
            return res, {"chamadas": chamadas, "enviada": False, "pior_caso_usd": str(pior), "ferramentas_usadas": usadas}
        if not self.mock and not chave:
            res.erro = "variável %s ausente" % ENV_CHAVE
            res.requisicao["enviada"] = False
            return res, {"chamadas": chamadas, "enviada": False}
        res.requisicao["enviada"] = True
        if os.environ.get("SEMINARIO_TEST_CRASH") == "apos_reserva":
            sys.stderr.write("queda simulada logo após a reserva\n")
            sys.stderr.flush()
            os._exit(86)
        res = completar_deepseek(res, cfg_ds, corpo_bytes, chave, timeout, mock=self.mock, transporte=self.transporte)
        res.requisicao["enviada"] = True
        info = {"chamada": chamada, "enviada": True, "reserva_usd": str(pior)}
        if res.respondeu:
            info["custo_usd"] = str(self.orcamento.liquidar(chamada, pior, res.uso, res.erro or "resposta recebida"))
        else:
            info["observacao"] = "sem resposta após o envio: reserva mantida (falha fechada), sem nova tentativa"
            self.registro.acrescentar({"tipo": "orcamento_reserva_mantida", "chamada": chamada, "reserva_usd": str(pior),
                                       "motivo": res.erro, "quando_utc": agora()[0], "quando_cuiaba": agora()[1]})
        chamadas.append(info)
        msg = None
        try:
            msg = res.resposta["corpo"]["choices"][0]["message"]
        except Exception:
            msg = None
        tool_calls = (msg or {}).get("tool_calls") or []
        self.registro.acrescentar({
            "tipo": "deepseek_etapa", "fala": fala_n, "etapa": rodada_api, "chamada": chamada,
            "requisicao_bruta": res.requisicao, "resposta_bruta": res.resposta, "status": "OK" if res.respondeu else "FALHOU",
            "sha256": {"requisicao_bruta": sha256_texto(res.requisicao), "resposta_bruta": sha256_texto(res.resposta)},
            "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
        })
        if not tool_calls or not res.respondeu or res.codigo != 200:
            if not res.ok and tool_calls:
                res.ok = False
            if res_final is not None and not res.ok and not tool_calls and res.texto == "":
                pass
            res.requisicao = res.requisicao
            return res, {"chamadas": chamadas, "ferramentas_usadas": usadas}
        # executa as ferramentas pedidas
        assistente = {"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls}
        if msg.get("reasoning_content") is not None:
            assistente["reasoning_content"] = msg.get("reasoning_content")
        mensagens.append(assistente)
        if msg.get("content"):
            dizer("   [DeepSeek] " + msg["content"].strip())
        for tc in tool_calls:
            nome = (tc.get("function") or {}).get("name", "")
            bruto_args = (tc.get("function") or {}).get("arguments", "{}")
            try:
                args = json.loads(bruto_args) if isinstance(bruto_args, str) else (bruto_args or {})
            except ValueError:
                args = {"_argumentos_invalidos": bruto_args}
            if usadas >= max_f:
                resultado = "RECUSADO: limite de %d ferramentas por turno atingido" % max_f
            else:
                usadas += 1
                if nome in getattr(self, "mcp_ferramentas", {}):
                    resultado = chamar_mcp(self, nome, args if isinstance(args, dict) else {})
                elif self.modo == "debate":
                    resultado = "RECUSADO: no modo debate só estão disponíveis as ferramentas MCP."
                else:
                    resultado = executar_ferramenta(nome, args if isinstance(args, dict) else {}, self.camara or self.pasta,
                                                    cfg_f, mock=self.mock)
            ini = agora()
            self.registro.acrescentar({
                "tipo": "ferramenta", "fala": fala_n, "participante": "deepseek", "etapa": rodada_api,
                "ferramenta": nome, "argumentos": args, "argumentos_brutos": bruto_args, "resultado": resultado,
                "id_chamada": tc.get("id"),
                "sha256": {"argumentos": sha256_texto(bruto_args if isinstance(bruto_args, str) else json.dumps(bruto_args)),
                           "resultado": sha256_texto(resultado)},
                "quando_utc": ini[0], "quando_cuiaba": ini[1],
            })
            dizer("   [ferramenta %d/%d] %s %s" % (usadas, max_f, nome, json.dumps(args, ensure_ascii=False)))
            for linha in resultado.splitlines()[:40]:
                dizer("      | " + linha)
            mensagens.append({"role": "tool", "tool_call_id": tc.get("id"), "content": resultado})
        res_final = res
        if usadas >= max_f and rodada_api > max_f + 1:
            res.texto = res.texto or "[Turno encerrado: limite de ferramentas.]"
            res.ok = True
            return res, {"chamadas": chamadas, "ferramentas_usadas": usadas}


_turno_deepseek_original = Seminario._turno_deepseek


def _turno_deepseek_roteador(self, part, prompt, timeout, rodada):
    if getattr(self, "tipo_turno_atual", "fala") in ("proposta", "votacao"):
        return _turno_deepseek_original(self, part, prompt, timeout, rodada)
    if self.modo == "camara" and self.cfg.get("ferramentas", {}).get("deepseek_ferramentas", True):
        return _turno_deepseek_ferramentas(self, part, prompt, timeout, rodada)
    if self.modo == "debate" and getattr(self, "mcp_ferramentas", None) and self.max_ferramentas > 0:
        return _turno_deepseek_ferramentas(self, part, prompt, timeout, rodada)
    return _turno_deepseek_original(self, part, prompt, timeout, rodada)


Seminario._turno_deepseek = _turno_deepseek_roteador





# ================================================================ MCP, NÍVEIS, LEITURA E IMAGENS
import base64
import mimetypes
import queue
import struct
import threading
import xml.etree.ElementTree as ET

ENV_GITHUB = "GITHUB_PERSONAL_ACCESS_TOKEN"
SEGREDOS_EXTRAS = {ENV_GITHUB}
EXT_IMAGENS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
PROIBIDOS = ("wandering-dream-30529528", "coordia")


def _evento(self, dados):
    u, c = agora()
    d = dict(dados)
    d.setdefault("quando_utc", u)
    d.setdefault("quando_cuiaba", c)
    return self.registro.acrescentar(d)


def _contem_proibido(obj):
    t = json.dumps(obj, ensure_ascii=False).lower()
    return next((p for p in PROIBIDOS if p in t), None)


def _resolver_exe(nome):
    if nome in ("python", "{python}"):
        return sys.executable
    achado = shutil.which(nome)
    return achado or nome


# Lista de permissão mínima para subprocessos. No Windows os nomes não diferenciam maiúsculas.
VARIAVEIS_PERMITIDAS = ("PATH", "SystemRoot", "TEMP", "TMP", "HOME", "USERPROFILE",
                        "APPDATA", "LOCALAPPDATA", "LANG", "PYTHONIOENCODING")


def _ambiente_limpo():
    """Só as variáveis da lista de permissão; todo o resto (chaves, tokens, senhas) fica de fora."""
    permitidas = {n.upper() for n in VARIAVEIS_PERMITIDAS}
    env = {}
    for k, v in os.environ.items():
        if k.upper() in permitidas and k.upper() not in (ENV_CHAVE, ENV_ZIP):
            env[k] = v
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _matar_arvore(proc):
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
        proc.kill()
    except Exception:
        pass


class _MCPSimulado:
    def __init__(self, nome):
        self.nome = nome
        self.proc = None


class ServidorMCP:
    """Cliente MCP mínimo via stdio: mensagens JSON-RPC 2.0 separadas por linha."""

    def __init__(self, nome, cfg, sem, pasta_trabalho):
        self.nome = nome
        self.cfg = cfg
        self.sem = sem
        self.pasta_trabalho = pasta_trabalho
        self.proc = None
        self.fila = queue.Queue()
        self.id = 0
        self.erros = []
        self.timeout = float(cfg.get("timeout_s", 60))

    def iniciar(self):
        c = self.cfg
        cmd = list(c.get("comando") or ([c["command"]] + list(c.get("args", [])) if c.get("command") else []))
        if not cmd or not all(isinstance(x, str) for x in cmd):
            raise ErroSeminario("MCP %s: informe 'comando' como lista de textos." % self.nome)
        cmd = [x.replace("{camara}", self.pasta_trabalho) for x in cmd]
        cmd[0] = _resolver_exe(cmd[0])
        env = _ambiente_limpo()
        repassar = list(c.get("env_vars", []))
        if not all(isinstance(x, str) for x in repassar):
            raise ErroSeminario("MCP %s: env_vars deve listar nomes de variáveis." % self.nome)
        for n in repassar:
            if n in (ENV_CHAVE, ENV_ZIP):
                raise ErroSeminario("MCP %s: a variável %s não pode ser repassada." % (self.nome, n))
            if not os.environ.get(n):
                raise ErroSeminario("MCP %s: defina a variável de ambiente %s." % (self.nome, n))
            env[n] = os.environ[n]
            SEGREDOS_EXTRAS.add(n)
        env.update({str(k): str(v) for k, v in (c.get("env") or {}).items()})
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     cwd=self.pasta_trabalho, env=env)
        threading.Thread(target=self._ler_saida, daemon=True).start()
        threading.Thread(target=self._ler_erros, daemon=True).start()
        ini = self.pedir("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "seminario-superlab", "version": VERSAO},
        })
        self.enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
        ferramentas = []
        cursor = None
        for _ in range(100):
            r = self.pedir("tools/list", {"cursor": cursor} if cursor else {})
            ferramentas.extend(r.get("tools") or [])
            cursor = r.get("nextCursor")
            if not cursor:
                break
        return ini.get("serverInfo"), ferramentas

    def _ler_saida(self):
        try:
            for linha in iter(self.proc.stdout.readline, b""):
                t = linha.decode("utf-8", errors="replace").strip()
                if not t:
                    continue
                try:
                    self.fila.put(json.loads(t))
                except ValueError:
                    self.erros.append(t[:500])
        except Exception:
            pass
        self.fila.put(None)

    def _ler_erros(self):
        try:
            for linha in iter(self.proc.stderr.readline, b""):
                self.erros.append(linha.decode("utf-8", errors="replace").rstrip())
                if len(self.erros) > 100:
                    del self.erros[:50]
        except Exception:
            pass

    def enviar(self, msg):
        if not self.proc or self.proc.poll() is not None:
            raise ErroSeminario("MCP %s não está em execução." % self.nome)
        dados = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(dados)
        self.proc.stdin.flush()

    def pedir(self, metodo, params):
        self.id += 1
        ident = self.id
        self.enviar({"jsonrpc": "2.0", "id": ident, "method": metodo, "params": params})
        limite = time.monotonic() + limitar_timeout(float(self.cfg.get("timeout_inicio_s", 60)) if metodo == "initialize" else self.timeout)
        while True:
            restante = limite - time.monotonic()
            if restante <= 0:
                raise ErroSeminario("MCP %s: tempo esgotado em %s." % (self.nome, metodo))
            try:
                msg = self.fila.get(timeout=restante)
            except queue.Empty:
                raise ErroSeminario("MCP %s: tempo esgotado em %s." % (self.nome, metodo))
            if msg is None:
                raise ErroSeminario("MCP %s encerrou durante %s. %s" % (
                    self.nome, metodo, " ".join(self.erros)[-1000:]))
            if not isinstance(msg, dict):
                continue
            if "method" in msg:
                if "id" in msg:
                    if msg.get("method") == "ping":
                        self.enviar({"jsonrpc": "2.0", "id": msg["id"], "result": {}})
                    else:
                        self.enviar({"jsonrpc": "2.0", "id": msg["id"],
                                     "error": {"code": -32601, "message": "Método não suportado"}})
                continue
            if msg.get("id") != ident:
                continue
            if "error" in msg:
                raise ErroSeminario("MCP %s: erro em %s: %s" % (
                    self.nome, metodo, json.dumps(msg["error"], ensure_ascii=False)))
            return msg.get("result") or {}

    def encerrar(self):
        if not self.proc:
            return
        try:
            if self.proc.stdin:
                try:
                    self.proc.stdin.close()
                except Exception:
                    pass
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                _matar_arvore(self.proc)
                try:
                    self.proc.wait(timeout=5)
                except Exception:
                    pass
        finally:
            for f in (self.proc.stdout, self.proc.stderr):
                try:
                    if f and self.proc.poll() is not None:
                        f.close()
                except Exception:
                    pass


def _lista_mcp(cfg):
    m = cfg.get("mcp_servers") or []
    if isinstance(m, dict):
        itens = []
        for nome, c in m.items():
            if not isinstance(c, dict):
                raise ErroSeminario("mcp_servers: configuração inválida para %s." % nome)
            d = dict(c)
            d["nome"] = nome
            itens.append(d)
        m = itens
    if not isinstance(m, list):
        raise ErroSeminario("mcp_servers deve ser uma lista ou um objeto com os servidores stdio.")
    nomes = set()
    for c in m:
        if not isinstance(c, dict) or not isinstance(c.get("nome"), str) or not c["nome"]:
            raise ErroSeminario("Cada servidor MCP precisa de um campo 'nome'.")
        if c["nome"] in nomes:
            raise ErroSeminario("Servidor MCP repetido: %s" % c["nome"])
        nomes.add(c["nome"])
        p = _contem_proibido(c)
        if p:
            raise ErroSeminario("MCP %s recusado: conexão proibida (%s)." % (c["nome"], p))
        env = c.get("env") or {}
        if not isinstance(env, dict):
            raise ErroSeminario("MCP %s: 'env' deve ser um objeto." % c["nome"])
        for k in env:
            if re.search(r"token|secret|password|senha|api[_-]?key|authorization", str(k), re.I):
                raise ErroSeminario("MCP %s: não grave segredos na configuração; use env_vars para repassar %s."
                                    % (c["nome"], k))
        for k in ("token", "password", "api_key", "url"):
            if k in c:
                if k == "url":
                    raise ErroSeminario("MCP %s: o orquestrador aceita somente servidores stdio." % c["nome"])
                raise ErroSeminario("MCP %s: não grave segredos na configuração." % c["nome"])
    return m


def iniciar_mcp(self):
    self.mcp = []
    self.mcp_ferramentas = {}
    self.mcp_definicoes = []
    ip = self.camara or self.pasta
    for c in _lista_mcp(self.cfg):
        nome = c["nome"]
        if c.get("habilitado", True) is False:
            continue
        if self.mock:
            simuladas = c.get("ferramentas_simuladas") or c.get("ferramentas_permitidas") or []
            _evento(self, {"tipo": "mcp_ignorado", "servidor": nome, "simulado": True,
                           "ferramentas_simuladas": list(simuladas),
                           "motivo": "modo simulado: servidor MCP nunca é iniciado; chamadas são simuladas"})
            for original in simuladas:
                alias = re.sub(r"[^a-zA-Z0-9_-]", "_", "mcp_%s_%s" % (nome, original))[:64]
                self.mcp_ferramentas[alias] = (_MCPSimulado(nome), original)
                self.mcp_definicoes.append({"type": "function", "function": {
                    "name": alias, "description": "[MCP %s simulado] %s" % (nome, original),
                    "parameters": {"type": "object", "properties": {}}}})
            dizer("MCP %s simulado no modo simulado (servidor não iniciado)." % nome)
            continue
        srv = ServidorMCP(nome, c, self, ip)
        self.mcp.append(srv)
        try:
            info, ferramentas = srv.iniciar()
        except Exception as e:
            _evento(self, {"tipo": "mcp_falhou", "servidor": nome, "erro": str(e)})
            dizer("MCP %s FALHOU ao iniciar: %s" % (nome, e))
            srv.encerrar()
            if c.get("obrigatorio", False):
                raise ErroSeminario(str(e))
            continue
        permitidas = c.get("ferramentas_permitidas")
        bloqueadas = c.get("ferramentas_bloqueadas") or []
        expostas = []
        for f in ferramentas:
            original = f.get("name")
            if not isinstance(original, str):
                continue
            if permitidas is not None and original not in permitidas:
                continue
            if original in bloqueadas:
                continue
            base = re.sub(r"[^a-zA-Z0-9_-]", "_", "mcp_%s_%s" % (nome, original))
            alias = base[:64]
            n = 2
            while alias in self.mcp_ferramentas:
                suf = "_%d" % n
                alias = base[:64 - len(suf)] + suf
                n += 1
            esquema = f.get("inputSchema") or {"type": "object", "properties": {}}
            if not isinstance(esquema, dict):
                esquema = {"type": "object", "properties": {}}
            elif esquema.get("type") != "object":
                esquema = dict(esquema)
                esquema["type"] = "object"
            self.mcp_ferramentas[alias] = (srv, original)
            self.mcp_definicoes.append({"type": "function", "function": {
                "name": alias,
                "description": ("[MCP %s] " % nome + str(f.get("description") or original))[:1024],
                "parameters": esquema}})
            expostas.append({"funcao": alias, "ferramenta": original})
        _evento(self, {"tipo": "mcp_iniciado", "servidor": nome, "pid": srv.proc.pid,
                       "diretorio": ip, "informacoes": info, "ferramentas": expostas})
        dizer("MCP %s iniciado: %d ferramenta(s) disponível(is) para o DeepSeek." % (nome, len(expostas)))


def chamar_mcp(self, alias, args):
    srv, original = self.mcp_ferramentas[alias]
    p = _contem_proibido(args)
    if p:
        texto = "RECUSADO: a chamada menciona um recurso proibido (%s)." % p
        _evento(self, {"tipo": "mcp_chamada", "fala": len(self.falas) + 1, "servidor": srv.nome,
                       "ferramenta_mcp": original, "funcao": alias, "argumentos": args,
                       "recusado": True, "resultado": texto})
        return texto
    bruto = None
    if isinstance(srv, _MCPSimulado):
        texto = "[SIMULADO] MCP %s/%s não executado no modo simulado: %s" % (
            srv.nome, original, json.dumps(args, ensure_ascii=False))
        _evento(self, {"tipo": "mcp_chamada", "fala": len(self.falas) + 1, "servidor": srv.nome,
                       "ferramenta_mcp": original, "funcao": alias, "argumentos": args,
                       "simulado": True, "resultado": texto})
        return texto
    try:
        bruto = srv.pedir("tools/call", {"name": original, "arguments": args})
        partes = []
        for item in bruto.get("content") or []:
            if not isinstance(item, dict):
                partes.append(str(item))
            elif item.get("type") == "text":
                partes.append(str(item.get("text", "")))
            elif item.get("type") == "resource":
                partes.append(json.dumps(item.get("resource"), ensure_ascii=False))
            elif item.get("type") in ("image", "audio"):
                partes.append("[%s recebido do MCP; tipo %s; conteúdo binário omitido]" % (
                    item.get("type"), item.get("mimeType", "")))
            else:
                partes.append(json.dumps(item, ensure_ascii=False))
        if not partes and bruto.get("structuredContent") is not None:
            partes.append(json.dumps(bruto["structuredContent"], ensure_ascii=False))
        texto = "\n".join(partes)
        if bruto.get("isError"):
            texto = "ERRO DO MCP: " + texto
    except Exception as e:
        texto = "erro no MCP %s: %s" % (srv.nome, e)
    bruto_log = None
    if bruto is not None:
        bruto_log = json.loads(json.dumps(bruto, ensure_ascii=False))
        for item in bruto_log.get("content") or []:
            if isinstance(item, dict) and item.get("type") in ("image", "audio") and "data" in item:
                dado = str(item.pop("data"))
                item["data_sha256"] = sha256_texto(dado)
                item["data_omitido"] = True
    _evento(self, {"tipo": "mcp_chamada", "fala": len(self.falas) + 1, "servidor": srv.nome,
                   "ferramenta_mcp": original, "funcao": alias, "argumentos": args,
                   "resposta_mcp": bruto_log, "resultado": texto})
    limite = int(self.cfg.get("ferramentas", {}).get("limite_saida_ferramenta_chars", 8000))
    if len(texto) > limite:
        texto = texto[:limite] + "\n[SAÍDA TRUNCADA em %d caracteres]" % limite
    return texto


def encerrar_mcp(self):
    if getattr(self, "_mcp_encerrado", False):
        return
    self._mcp_encerrado = True
    for srv in getattr(self, "mcp", []):
        pid = srv.proc.pid if srv.proc else None
        srv.encerrar()
        try:
            _evento(self, {"tipo": "mcp_encerrado", "servidor": srv.nome, "pid": pid,
                           "codigo_saida": srv.proc.poll() if srv.proc else None})
        except Exception:
            pass


Seminario.iniciar_mcp = iniciar_mcp
Seminario.encerrar_mcp = encerrar_mcp




# ---------------------------------------------------------------- leitura e criação
SIMULACAO_FERRAMENTAS = {"mock": False}


def _rodar_auxiliar(cmd, timeout=60):
    if SIMULACAO_FERRAMENTAS["mock"]:
        return subprocess.CompletedProcess(cmd, 1, "", "[SIMULADO] programa auxiliar não executado no modo simulado")
    timeout = limitar_timeout(timeout)
    if timeout <= 0:
        return subprocess.CompletedProcess(cmd, 1, "", "prazo da sessão ou do turno esgotado")
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", errors="replace", timeout=timeout, env=_ambiente_limpo())


def _metadados_imagem(alvo):
    with open(alvo, "rb") as f:
        d = f.read(1024 * 1024)
    meta = {"arquivo": os.path.basename(alvo), "bytes": os.path.getsize(alvo),
            "tipo": mimetypes.guess_type(alvo)[0] or "desconhecido", "sha256": sha256_arquivo(alvo)}
    try:
        if d[:8] == b"\x89PNG\r\n\x1a\n":
            meta["largura"], meta["altura"] = struct.unpack(">II", d[16:24])
        elif d[:6] in (b"GIF87a", b"GIF89a"):
            meta["largura"], meta["altura"] = struct.unpack("<HH", d[6:10])
        elif d[:2] == b"BM":
            meta["largura"], meta["altura"] = struct.unpack("<ii", d[18:26])
        elif d[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(d):
                if d[i] != 0xFF:
                    i += 1
                    continue
                marca = d[i + 1]
                if marca in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    alt, larg = struct.unpack(">HH", d[i + 5:i + 9])
                    meta["largura"], meta["altura"] = larg, alt
                    break
                if marca in (0xD8, 0xD9) or marca == 0xFF:
                    i += 1
                    continue
                tam = struct.unpack(">H", d[i + 2:i + 4])[0]
                i += 2 + tam
        elif d[:4] == b"RIFF" and d[8:12] == b"WEBP" and d[12:16] == b"VP8X":
            meta["largura"] = int.from_bytes(d[24:27], "little") + 1
            meta["altura"] = int.from_bytes(d[27:30], "little") + 1
    except (struct.error, ValueError):
        pass
    return meta


def _python_tem(modulo):
    try:
        import importlib.util
        return importlib.util.find_spec(modulo) is not None
    except (ImportError, ValueError):
        return False


def ferramenta_leitura_criacao(nome, args, camara, cfg_f):
    extensoes = EXT_IMAGENS | {".bmp", ".tif", ".tiff", ".svg"}
    if nome == "ler_documento":
        alvo = caminho_na_camara(camara, args.get("caminho"))
        ext = os.path.splitext(alvo)[1].lower()
        if ext in (".txt", ".md", ".csv", ".json", ".svg"):
            with open(alvo, "r", encoding="utf-8-sig", errors="replace") as f:
                texto = f.read()
            if ext == ".json":
                try:
                    texto = json.dumps(json.loads(texto), ensure_ascii=False, indent=2)
                except ValueError:
                    pass
            return texto
        if ext == ".docx":
            with zipfile.ZipFile(alvo) as z:
                info = z.getinfo("word/document.xml")
                if info.file_size > 20 * 1024 * 1024:
                    return "INDISPONÍVEL: o conteúdo do DOCX é grande demais."
                bruto = z.read(info)
            if b"<!DOCTYPE" in bruto.upper() or b"<!ENTITY" in bruto.upper():
                return "RECUSADO: DOCX com declaração XML não permitida."
            raiz = ET.fromstring(bruto)
            w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            linhas = []
            for p in raiz.iter(w + "p"):
                partes = []
                for e in p.iter():
                    if e.tag == w + "t":
                        partes.append(e.text or "")
                    elif e.tag == w + "tab":
                        partes.append("\t")
                    elif e.tag in (w + "br", w + "cr"):
                        partes.append("\n")
                linhas.append("".join(partes))
            return "\n".join(linhas)
        if ext == ".pdf":
            exe = shutil.which("pdftotext")
            if exe:
                p = _rodar_auxiliar([exe, "-enc", "UTF-8", "-layout", alvo, "-"])
                if p.returncode != 0:
                    return "erro ao ler PDF com pdftotext: " + p.stderr[-2000:]
                return p.stdout if p.stdout.strip() else "PDF sem texto extraível (pode ser um documento digitalizado)."
            if _python_tem("pypdf"):
                codigo = ("import sys\nfrom pypdf import PdfReader\n"
                          "sys.stdout.reconfigure(encoding='utf-8')\n"
                          "print('\\n'.join((p.extract_text() or '') for p in PdfReader(sys.argv[1]).pages))\n")
                p = _rodar_auxiliar([sys.executable, "-c", codigo, alvo])
                if p.returncode == 0:
                    return p.stdout or "PDF sem texto extraível."
                return "erro ao ler PDF com pypdf: " + p.stderr[-2000:]
            return "INDISPONÍVEL: leitura de PDF requer pdftotext (Poppler) ou pypdf; nenhum dos dois está instalado."
        return "INDISPONÍVEL: formato %s não suportado. Use PDF, TXT, MD, CSV, JSON ou DOCX." % (ext or "(sem extensão)")

    if nome == "descrever_imagem":
        alvo = caminho_na_camara(camara, args.get("caminho"))
        if os.path.splitext(alvo)[1].lower() not in extensoes:
            return "INDISPONÍVEL: o arquivo não é uma imagem suportada."
        meta = _metadados_imagem(alvo)
        saida = "Metadados:\n" + json.dumps(meta, ensure_ascii=False, indent=2)
        saida += "\nO DeepSeek não recebe imagens; aqui há apenas metadados e OCR. GPT e Grok são os participantes que veem imagens."
        exe = shutil.which("tesseract")
        if not exe:
            return saida + "\nOCR INDISPONÍVEL: tesseract não está instalado."
        p = _rodar_auxiliar([exe, alvo, "stdout"], timeout=120)
        if p.returncode != 0:
            return saida + "\nOCR falhou: " + p.stderr[-2000:]
        return saida + "\nOCR (tesseract):\n" + (p.stdout.strip() or "(nenhum texto reconhecido)")

    if nome == "criar_imagem":
        caminho = args.get("caminho")
        svg = args.get("svg")
        if not isinstance(svg, str) or not svg.strip():
            return "erro: informe o conteúdo SVG no campo 'svg'."
        alvo = caminho_na_camara(camara, caminho)
        ext = os.path.splitext(alvo)[1].lower()
        if ext not in (".svg", ".png"):
            return "erro: o caminho deve terminar em .svg ou .png."
        if re.search(r"<!DOCTYPE|<!ENTITY", svg, re.I):
            return "RECUSADO: SVG com DOCTYPE ou ENTITY não é permitido."
        try:
            raiz = ET.fromstring(svg)
        except ET.ParseError as e:
            return "erro: SVG inválido: %s" % e
        if raiz.tag.split("}")[-1].lower() != "svg":
            return "erro: o elemento raiz precisa ser <svg>."
        for e in raiz.iter():
            tag = e.tag.split("}")[-1].lower()
            if tag in ("script", "foreignobject"):
                return "RECUSADO: SVG contém elemento não permitido (%s)." % tag
            for k, v in e.attrib.items():
                kk = k.split("}")[-1].lower()
                if kk.startswith("on"):
                    return "RECUSADO: SVG contém atributo de evento."
                if kk == "href" and not v.strip().startswith(("#", "data:image/png", "data:image/jpeg")):
                    return "RECUSADO: SVG referencia recurso externo."
        if re.search(r"url\(\s*['\"]?\s*(?!#|data:image/(png|jpeg))", svg, re.I) or re.search(r"@import", svg, re.I):
            return "RECUSADO: SVG referencia recurso externo."
        svg_rel = os.path.splitext(caminho)[0] + ".svg"
        png_rel = os.path.splitext(caminho)[0] + ".png"
        alvo_svg = caminho_na_camara(camara, svg_rel)
        alvo_png = caminho_na_camara(camara, png_rel)
        os.makedirs(os.path.dirname(alvo_svg), exist_ok=True)
        with open(alvo_svg, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        resultado = "SVG gravado: " + svg_rel.replace("\\", "/")
        if ext == ".svg" and args.get("png") is False:
            return resultado
        falhas = []
        if _python_tem("cairosvg"):
            codigo = "import sys,cairosvg\ncairosvg.svg2png(url=sys.argv[1],write_to=sys.argv[2])\n"
            p = _rodar_auxiliar([sys.executable, "-c", codigo, alvo_svg, alvo_png])
            if p.returncode == 0 and os.path.isfile(alvo_png):
                return resultado + "\nPNG gravado: " + png_rel.replace("\\", "/")
            falhas.append("cairosvg: " + p.stderr[-500:].strip())
        exe = shutil.which("inkscape")
        if exe:
            p = _rodar_auxiliar([exe, alvo_svg, "--export-type=png", "--export-filename=" + alvo_png])
            if p.returncode == 0 and os.path.isfile(alvo_png):
                return resultado + "\nPNG gravado: " + png_rel.replace("\\", "/")
            falhas.append("inkscape: " + p.stderr[-500:].strip())
        return resultado + "\nPNG INDISPONÍVEL: " + ("; ".join(falhas) if falhas else "cairosvg e inkscape não estão instalados.")
    raise ErroSeminario("ferramenta desconhecida: " + nome)


_executar_ferramenta_base = executar_ferramenta


def executar_ferramenta(nome, args, camara, cfg_f, mock=False):
    if nome not in ("ler_documento", "descrever_imagem", "criar_imagem"):
        return _executar_ferramenta_base(nome, args, camara, cfg_f, mock=mock)
    limite = int(cfg_f.get("limite_saida_ferramenta_chars", 8000))
    anterior_mock = SIMULACAO_FERRAMENTAS["mock"]
    SIMULACAO_FERRAMENTAS["mock"] = bool(mock)
    try:
        saida = ferramenta_leitura_criacao(nome, args, camara, cfg_f)
    except ErroSeminario as e:
        saida = str(e)
    except Exception as e:
        saida = "erro na ferramenta %s: %s: %s" % (nome, type(e).__name__, e)
    finally:
        SIMULACAO_FERRAMENTAS["mock"] = anterior_mock
    if len(saida) > limite:
        saida = saida[:limite] + "\n[SAÍDA TRUNCADA em %d caracteres]" % limite
    return saida


FERRAMENTAS_DEEPSEEK.extend([
    {"type": "function", "function": {"name": "ler_documento",
        "description": "Extrai texto de PDF, TXT, MD, CSV, JSON ou DOCX dentro da câmara.",
        "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}}, "required": ["caminho"]}}},
    {"type": "function", "function": {"name": "descrever_imagem",
        "description": "Devolve metadados e OCR local de uma imagem da câmara. Não fornece visão da imagem.",
        "parameters": {"type": "object", "properties": {"caminho": {"type": "string"}}, "required": ["caminho"]}}},
    {"type": "function", "function": {"name": "criar_imagem",
        "description": "Salva um SVG escrito por você na câmara e tenta gerar também um PNG.",
        "parameters": {"type": "object", "properties": {
            "caminho": {"type": "string", "description": "Caminho terminado em .svg ou .png"},
            "svg": {"type": "string", "description": "Conteúdo completo do SVG"},
            "png": {"type": "boolean", "description": "Gerar PNG também (padrão: sim)"}},
            "required": ["caminho", "svg"]}}},
])


# ---------------------------------------------------------------- imagens de entrada
def preparar_imagens(self):
    self.imagens_anexadas = []
    for origem in (getattr(self.args, "imagens", None) or []):
        origem = os.path.abspath(origem)
        ext = os.path.splitext(origem)[1].lower()
        if not os.path.isfile(origem) or ext not in EXT_IMAGENS:
            raise ErroSeminario("Imagem inválida ou inexistente (%s). Use PNG, JPG, GIF ou WEBP." % origem)
        base = self.camara or self.pasta
        real_base = os.path.realpath(base)
        if os.path.realpath(origem).startswith(real_base.rstrip(os.sep) + os.sep) and self.camara:
            destino = os.path.realpath(origem)
        else:
            n = 1
            nome = os.path.basename(origem)
            while True:
                rel = os.path.join("anexos", os.path.basename(nome))
                destino = os.path.join(base, rel)
                self_dest = caminho_na_camara(base, destino)
                if not os.path.exists(self_dest):
                    destino = self_dest
                    break
                if sha256_arquivo(self_dest) == sha256_arquivo(origem):
                    destino = self_dest
                    break
                n += 1
                nome = "%s-%d%s" % (os.path.splitext(os.path.basename(origem))[0], n, ext)
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            shutil.copyfile(origem, destino)
        self.imagens_anexadas.append(destino)
        _evento(self, {"tipo": "imagem_anexada", "arquivo": destino, "sha256": sha256_arquivo(destino)})


def imagens_atuais(self):
    cfg_i = self.cfg.get("imagens", {})
    lista = []
    for p in getattr(self, "imagens_anexadas", []):
        if os.path.isfile(p):
            if self.camara:
                try:
                    caminho_na_camara(self.camara, p)
                except ErroSeminario:
                    continue
            lista.append(p)
    if self.camara and cfg_i.get("detectar_na_camara", True):
        achadas = []
        for raiz, dirs, arquivos in os.walk(self.camara):
            dirs[:] = sorted(d for d in dirs if d not in IGNORAR_DIRS)
            for a in sorted(arquivos):
                if os.path.splitext(a)[1].lower() not in EXT_IMAGENS:
                    continue
                c = os.path.join(raiz, a)
                try:
                    c = caminho_na_camara(self.camara, c)
                    if os.path.isfile(c):
                        achadas.append((os.path.getmtime(c), c))
                except (ErroSeminario, OSError):
                    continue
        for _, c in sorted(achadas, key=lambda x: (-x[0], x[1])):
            if c not in lista:
                lista.append(c)
    limite = int(cfg_i.get("max_por_turno", 8))
    return lista[:max(0, limite)]


Seminario.preparar_imagens = preparar_imagens
Seminario.imagens_atuais = imagens_atuais




# ---------------------------------------------------------------- escolha de modelo e esforço
RE_PEDIR_NIVEL = re.compile(r"^\s*(?:[-*]\s*)?\x60?PEDIR_NIVEL:\s*(.+?)\x60?\s*$")
RE_DEFINIR_NIVEL = re.compile(r"^\s*(?:[-*]\s*)?\x60?DEFINIR_NIVEL:\s*([^|]+?)\s*\|\s*(.+?)\x60?\s*$")


def _niveis(self):
    if not hasattr(self, "_nivel"):
        self._nivel = {}
        for pid, c in (self.cfg.get("niveis") or {}).items():
            p = dict(c.get("padrao") or {})
            self._nivel[pid] = {"modelo": p.get("modelo"), "esforco": p.get("esforco"), "origem": "padrão inicial"}
    return self._nivel


def validar_niveis(cfg):
    niveis = cfg.get("niveis") or {}
    for pid, c in niveis.items():
        if pid not in cfg["participantes"]:
            raise ErroSeminario("Níveis configurados para participante desconhecido: %s" % pid)
        p = c.get("padrao") or {}
        if p.get("modelo") not in (c.get("modelos") or []) or p.get("esforco") not in (c.get("esforcos") or []):
            raise ErroSeminario("Nível padrão inválido para %s." % pid)
    ds = cfg["deepseek"]
    if "deepseek" in niveis:
        for m in niveis["deepseek"]["modelos"]:
            precos_modelo_ds(ds, m)


def precos_modelo_ds(ds, modelo):
    tabela = ds.get("precos_por_modelo") or {}
    efetivo = (ds.get("aliases") or {}).get(modelo, modelo)
    if modelo in tabela:
        p = tabela[modelo]
    elif efetivo in tabela:
        p = tabela[efetivo]
    elif efetivo == ds.get("modelo"):
        p = ds.get("precos") or {}
    else:
        raise ErroSeminario("Sem preços configurados para o modelo DeepSeek %s. Execução recusada." % modelo)
    for campo in ("entrada_sem_cache_por_milhao", "saida_por_milhao"):
        try:
            v = Decimal(str(p.get(campo)))
        except InvalidOperation:
            v = Decimal(0)
        if not v.is_finite() or v <= 0:
            raise ErroSeminario("Preço inválido para o modelo DeepSeek %s (%s)." % (modelo, campo))
    for campo in ("entrada_sem_cache_por_milhao", "saida_por_milhao"):
        pass
    return p


def _desc_nivel(n):
    if not n:
        return "sem nível configurado"
    return "%s/%s" % (n.get("modelo"), n.get("esforco"))


def interpretar_nivel(self, pid, pedido):
    c = (self.cfg.get("niveis") or {}).get(pid)
    if not c:
        raise ErroSeminario("não há níveis configurados para %s" % pid)
    atual = dict(_niveis(self)[pid])
    pedido = pedido.strip().strip("\x60").strip("<>").strip()
    modelos = c.get("modelos") or []
    esforcos = c.get("esforcos") or []
    if "/" in pedido:
        modelo, esforco = [x.strip() for x in pedido.rsplit("/", 1)]
    elif pedido.lower() in esforcos:
        modelo, esforco = atual["modelo"], pedido.lower()
    elif pedido in modelos:
        modelo, esforco = pedido, atual["esforco"]
    else:
        raise ErroSeminario("nível desconhecido '%s'" % pedido)
    modelo = modelo or atual["modelo"]
    esforco = (esforco or atual["esforco"]).lower()
    if modelo not in modelos:
        raise ErroSeminario("modelo '%s' não está entre os disponíveis para %s" % (modelo, pid))
    if esforco not in esforcos:
        raise ErroSeminario("esforço '%s' não está entre os disponíveis para %s" % (esforco, pid))
    restr = (c.get("esforcos_por_modelo") or {}).get(modelo)
    if restr and esforco not in restr:
        raise ErroSeminario("o modelo %s não aceita o esforço %s" % (modelo, esforco))
    return {"modelo": modelo, "esforco": esforco}


def aplicar_pedido_nivel(self, autor, alvo, pedido, fala, lider_na_fala):
    anterior = dict(_niveis(self).get(alvo) or {})
    erro = None
    novo = None
    if alvo not in self.cfg["participantes"]:
        erro = "participante desconhecido"
    elif autor != alvo and (lider_na_fala is None or autor != lider_na_fala):
        erro = "somente o líder vigente pode definir o nível de outro participante"
    else:
        try:
            novo = interpretar_nivel(self, alvo, pedido)
        except ErroSeminario as e:
            erro = str(e)
    dados = {
        "tipo": "nivel_recusado" if erro else "nivel_escolhido",
        "fala": fala, "autor": autor, "participante": alvo, "pedido": pedido,
        "anterior": _desc_nivel(anterior) if anterior else None,
        "novo": _desc_nivel(novo) if novo else None,
        "vale_a_partir_de": "próximo turno de %s" % alvo,
        "errou": None,
    }
    dados.pop("errou")
    if erro:
        dados["motivo"] = erro
        dizer("   (nível recusado: %s pediu '%s' para %s: %s)" % (autor, pedido, alvo, erro))
    else:
        novo["origem"] = ("escolha do próprio participante" if autor == alvo else "definido pelo líder %s" % autor)
        self._nivel[alvo] = novo
        dados["origem"] = novo["origem"]
        if alvo == "deepseek" and hasattr(self, "orcamento"):
            ds = self.cfg["deepseek"]
            p = precos_modelo_ds(ds, novo["modelo"])
            mt = max_tokens_nivel(ds, novo["esforco"])
            orc = self.orcamento
            teto, _ = orc.teto_efetivo()
            restante = teto - Orcamento.estado(self.registro.ler())["comprometido"]
            minimo = Decimal(mt) * Decimal(str(p["saida_por_milhao"])) / Decimal(1000000)
            dados["reserva_minima_saida_usd"] = str(minimo.quantize(Decimal("0.000000001"), rounding=ROUND_UP))
            dados["saldo_usd"] = str(restante)
            dados["aviso_orcamento"] = ("o nível só será usado se a reserva completa couber no teto"
                                        if minimo > restante else "")
        dizer("   >>> NÍVEL: %s -> %s (%s)" % (alvo, _desc_nivel(novo), novo["origem"]))
    _evento(self, dados)


def max_tokens_nivel(ds, esforco):
    tabela = ds.get("max_tokens_por_esforco") or {}
    return int(tabela.get(esforco, ds["max_tokens"]))


def _preparar_deepseek_original(self):
    """Ajusta a API e a reserva ao nível escolhido, antes de qualquer chamada do turno."""
    base = dict(self.cfg["deepseek"])
    if "deepseek" not in (self.cfg.get("niveis") or {}):
        return
    n = _niveis(self)["deepseek"]
    modelo = n["modelo"]
    esforco = n["esforco"]
    p = precos_modelo_ds(base, modelo)
    base["modelo"] = (base.get("aliases") or {}).get(modelo, modelo)
    base["max_tokens"] = max_tokens_nivel(base, esforco)
    if esforco == "none":
        base["_parametros"] = {"thinking": {"type": "disabled"}}
    else:
        base["_parametros"] = {"thinking": {"type": "enabled"}, "reasoning_effort": esforco}
    self.ds_ativo = base
    self.orcamento.preco_entrada = Decimal(str(p["entrada_sem_cache_por_milhao"]))
    self.orcamento.preco_saida = Decimal(str(p["saida_por_milhao"]))
    self.orcamento.max_tokens = int(base["max_tokens"])


def preparar_deepseek(self):
    _preparar_deepseek_original(self)
    if "deepseek" not in (self.cfg.get("niveis") or {}):
        return
    padrao = self.cfg["niveis"]["deepseek"]["padrao"]
    atual = dict(self._nivel["deepseek"])
    if atual["modelo"] == padrao["modelo"] and atual["esforco"] == padrao["esforco"]:
        return
    orc = self.orcamento
    # Estimativa mínima com o prompt atual; a reserva definitiva continua sendo feita antes do envio.
    prompt = getattr(self, "_prompt_preparo", "") or ""
    corpo = json.dumps({"content": prompt}, ensure_ascii=False).encode("utf-8")
    cabe, pior, _, teto = orc.cabe(corpo)
    if cabe:
        return
    if self._tentar_extra_meio_sessao(getattr(self, "_rodada_preparo", 0)):
        cabe, pior, _, teto = orc.cabe(corpo)
        if cabe:
            return
    custo_atual = (orc.preco_entrada * Decimal(len(corpo)) + orc.preco_saida * Decimal(orc.max_tokens)) / Decimal(1000000)
    pp = precos_modelo_ds(self.cfg["deepseek"], padrao["modelo"])
    custo_padrao = (Decimal(len(corpo)) * Decimal(str(pp["entrada_sem_cache_por_milhao"])) +
                    Decimal(max_tokens_nivel(self.cfg["deepseek"], padrao["esforco"])) *
                    Decimal(str(pp["saida_por_milhao"]))) / Decimal(1000000)
    if custo_padrao >= custo_atual:
        return
    novo = {"modelo": padrao["modelo"], "esforco": padrao["esforco"],
            "origem": "retorno ao padrão por orçamento insuficiente"}
    self._nivel["deepseek"] = novo
    _preparar_deepseek_original(self)
    _evento(self, {"tipo": "nivel_fallback", "fala": len(self.falas) + 1, "participante": "deepseek",
                   "anterior": _desc_nivel(atual), "novo": _desc_nivel(novo),
                   "motivo": "a reserva estimada do nível escolhido não cabe no teto",
                   "reserva_estimada_usd": str(pior), "teto_efetivo_usd": str(teto)})
    dizer("   (DeepSeek voltou ao nível padrão %s: o nível %s não cabe no orçamento)" % (
        _desc_nivel(novo), _desc_nivel(atual)))


def _cfg_ds_ativa(self):
    return getattr(self, "ds_ativo", None) or self.cfg["deepseek"]


def instrucoes_capacidades(self, pid, imagens):
    partes = []
    niveis = self.cfg.get("niveis") or {}
    if pid in niveis:
        partes.append("NÍVEIS DISPONÍVEIS: você decide quais ferramentas e qual nível usar. Nada obriga a usar tudo.")
        alvos = list(niveis) if pid == self.lider else [pid]
        for a in alvos:
            c = niveis[a]
            partes.append("- %s: agora %s. Modelos: %s. Esforços: %s." % (
                a, _desc_nivel(_niveis(self).get(a)), ", ".join(c["modelos"]), ", ".join(c["esforcos"])))
            if a == "deepseek":
                ds = self.cfg["deepseek"]
                custos = []
                for m in c["modelos"]:
                    p = precos_modelo_ds(ds, m)
                    custos.append("%s entrada US$ %s e saída US$ %s por milhão" % (
                        m, p["entrada_sem_cache_por_milhao"], p["saida_por_milhao"]))
                partes.append("  Preços do DeepSeek: " + "; ".join(custos) +
                              ". Toda chamada respeita o teto absoluto de US$ %s." % TETO_ABSOLUTO)
        partes.append("Para mudar a partir do seu próximo turno, escreva numa linha própria: PEDIR_NIVEL: <modelo/esforco>. "
                      "Se não pedir, continua o nível atual.")
        if pid == self.lider:
            partes.append("Como líder vigente, você pode definir o nível de outro participante com: "
                          "DEFINIR_NIVEL: <participante> | <modelo/esforco>")
    if self.modo == "camara":
        if pid == "deepseek":
            nomes = [f["function"]["name"] for f in FERRAMENTAS_DEEPSEEK]
            nomes += list(getattr(self, "mcp_ferramentas", {}).keys())
            partes.append("FERRAMENTAS DISPONÍVEIS PARA VOCÊ: " + ", ".join(nomes) +
                          ". Você recebe texto, metadados e OCR das imagens; GPT e Grok são os que veem as imagens.")
        else:
            partes.append("CAPACIDADES DISPONÍVEIS: você pode usar as ferramentas do seu CLI, ler documentos e ver imagens, "
                          "pesquisar na web, executar testes e criar arquivos, gráficos e imagens escrevendo código "
                          "(por exemplo, matplotlib ou Pillow), sempre trabalhando na pasta da câmara: %s. "
                          "Os conectores MCP que o titular tiver configurado no seu CLI também estão disponíveis."
                          % self.camara)
    elif pid == "deepseek" and getattr(self, "mcp_ferramentas", None):
        partes.append("CONECTORES MCP DISPONÍVEIS: " + ", ".join(self.mcp_ferramentas.keys()))
    if imagens:
        txt = "IMAGENS DISPONÍVEIS NESTE TURNO:\n" + "\n".join("- " + p for p in imagens)
        if pid == "deepseek":
            txt += "\nUse descrever_imagem para metadados e OCR, ou peça a GPT ou Grok que descrevam o conteúdo visual."
        elif pid == "grok":
            txt += "\nAbra essas imagens com as suas ferramentas se quiser analisá-las."
        else:
            txt += "\nAs imagens foram anexadas a esta chamada. Escolha se vai usá-las."
        partes.append(txt)
    if getattr(self, "eleicao_ativa", False):
        partes.append("LÍDER VIGENTE: %s. A liderança muda por votação ao fim de cada rodada. "
                      "Somente o líder vigente pode definir o número de rodadas (DEFINIR_RODADAS: <total>), "
                      "liberar orçamento extra, definir níveis de outros e sair da câmara."
                      % (self.lider or "ainda não eleito"))
    return "\n".join(partes)




# ---------------------------------------------------------------- liderança por mérito
MAX_RODADAS_LIDER_CONSECUTIVAS = 3
RE_VOTO = re.compile(r"^\s*(?:[-*]\s*)?\x60?VOTO_LIDER:\s*(.*?)\s*$")
RE_RODADAS = re.compile(r"^\s*DEFINIR_RODADAS:\s*(\d+)\s*$")
RE_EVIDENCIA = re.compile(
    r"(^\s*EVID[EÊ]NCIA\s*:|https?://|\b[\w./-]+\.(?:py|md|json|txt|csv|svg|png|log|pdf|docx)\b|\b(?:teste|testes|diff)\b.*(?:passou|passaram|falhou|\d))",
    re.I | re.M)


def normalizar_participante(self, nome):
    n = str(nome).strip().strip("\x60*_ ").lower()
    for pid, p in self.cfg["participantes"].items():
        if n == pid.lower() or n == str(p.get("nome", "")).lower():
            return pid
    aliases = {"codex": "gpt", "chatgpt": "gpt", "grok cli": "grok", "deep seek": "deepseek"}
    a = aliases.get(n)
    return a if a in self.cfg["participantes"] else None


def ultima_evidencia(self, pid):
    for f in reversed(self.falas):
        if f.get("pid") != pid or f.get("status") != "OK":
            continue
        if f.get("tipo_fala") in ("votacao",):
            continue
        texto = "\n".join(l for l in f.get("texto", "").splitlines() if not RE_VOTO.match(l))
        if RE_EVIDENCIA.search(texto):
            return f["n"]
    return 0


def apurar_lideranca(self, votos, proxima_rodada):
    """Votos: lista de dicts com votante, texto e status. Aplica as regras e devolve o vencedor."""
    ordem = list(self.cfg["ordem"])
    atual = self.lider
    sequencia = getattr(self, "lider_sequencia", 0)
    barrado = atual if atual is not None and sequencia >= MAX_RODADAS_LIDER_CONSECUTIVAS else None
    contagem = {pid: 0 for pid in ordem}
    validos, descartados = [], []
    if barrado:
        dizer("   >>> IMPEDIMENTO: %s liderou %d rodadas consecutivas e não pode liderar a rodada %d."
              % (barrado, sequencia, proxima_rodada))
        _evento(self, {"tipo": "lider_impedido", "participante": barrado, "rodadas_consecutivas": sequencia,
                       "rodada": proxima_rodada, "volta_a_ser_elegivel_na_rodada": proxima_rodada + 1})
    for v in votos:
        votante = v["votante"]
        alvo, justificativa, motivo = None, "", None
        if v.get("status", "OK") != "OK":
            motivo = "o participante falhou e não votou"
        else:
            linhas = [RE_VOTO.match(l).group(1) for l in (v.get("texto") or "").splitlines() if RE_VOTO.match(l)]
            if not linhas:
                motivo = "nenhum voto informado"
            elif len(linhas) > 1:
                motivo = "mais de um voto na mesma fala"
            else:
                linha = linhas[0]
                if "|" in linha:
                    nome, justificativa = [x.strip() for x in linha.split("|", 1)]
                else:
                    nome = linha.strip()
                justificativa = justificativa.rstrip("\x60 ").strip()
                alvo = normalizar_participante(self, nome)
                if alvo is None or alvo not in ordem:
                    motivo = "participante desconhecido ou fora da ordem: %s" % nome
                elif alvo == votante:
                    motivo = "voto em si mesmo não é permitido"
                elif not justificativa:
                    motivo = "voto sem justificativa"
                elif alvo == barrado:
                    motivo = "candidato impedido por já ter liderado 3 rodadas consecutivas"
        reg = {"tipo": "voto_lider", "votante": votante, "candidato": alvo, "justificativa": justificativa,
               "fala": v.get("fala"), "rodada_eleita": proxima_rodada, "valido": motivo is None}
        if motivo:
            reg["motivo_descarte"] = motivo
            descartados.append(reg)
            dizer("   VOTO descartado: %s -> %s | %s (%s)" % (votante, alvo or "?", justificativa, motivo))
        else:
            contagem[alvo] += 1
            validos.append(reg)
            dizer("   VOTO válido: %s -> %s | %s" % (votante, alvo, justificativa))
        _evento(self, reg)

    elegiveis = [p for p in ordem if p != barrado]
    if not elegiveis:
        raise ErroSeminario("Não há participante elegível para liderar.")
    maximo = max(contagem[p] for p in elegiveis)
    empatados = [p for p in elegiveis if contagem[p] == maximo]
    evid = {p: ultima_evidencia(self, p) for p in elegiveis}
    if len(empatados) == 1:
        vencedor = empatados[0]
        criterio = "maioria dos votos"
    else:
        melhor = max(evid[p] for p in empatados)
        restantes = [p for p in empatados if evid[p] == melhor]
        if len(restantes) == 1:
            vencedor = restantes[0]
            criterio = "desempate pela contribuição com evidência mais recente (fala %d)" % melhor
        elif atual in restantes:
            vencedor = atual
            criterio = "desempate mantendo o líder atual"
        else:
            vencedor = next(p for p in ordem if p in restantes)
            criterio = "desempate pela ordem dos participantes"
        if maximo == 0:
            criterio = "nenhum voto válido para candidato elegível; " + criterio
    _evento(self, {"tipo": "apuracao_lider", "rodada_eleita": proxima_rodada, "contagem": contagem,
                   "votos_validos": len(validos), "votos_descartados": len(descartados),
                   "impedido": barrado, "vencedor": vencedor, "criterio": criterio,
                   "ultima_evidencia": evid})
    if vencedor == atual:
        self.lider_sequencia = sequencia + 1
    else:
        self.lider_sequencia = 1
        self.mandato = getattr(self, "mandato", 0) + 1
    self.lider = vencedor
    diz = ("APURAÇÃO para a rodada %d: %s | vencedor: %s (%s)" % (
        proxima_rodada, ", ".join("%s=%d" % (p, contagem[p]) for p in ordem), vencedor, criterio))
    dizer("   >>> " + diz)
    if atual != vencedor:
        _evento(self, {"tipo": "troca_lider", "anterior": atual, "novo": vencedor, "rodada": proxima_rodada,
                       "rodadas_consecutivas": self.lider_sequencia})
        dizer("   >>> TROCA DE LIDERANÇA: %s -> %s (rodada %d)" % (atual or "nenhum", vencedor, proxima_rodada))
    else:
        _evento(self, {"tipo": "lider_mantido", "lider": vencedor, "rodada": proxima_rodada,
                       "rodadas_consecutivas": self.lider_sequencia})
    if barrado is not None:
        pass
    if vencedor == barrado:
        raise ErroSeminario("Violação interna do limite de liderança.")
    return vencedor


def eleger(self, proxima_rodada):
    inicial = proxima_rodada == 1
    if inicial:
        self.lider_configurado = self.lider
        self.lider = None
        self.lider_sequencia = 0
        dizer("\n=== Abertura: propostas para escolher o líder da rodada 1 ===")
        for pid in self.cfg["ordem"]:
            self.turno(pid, 0, tipo_fala="proposta")
    dizer("\n=== Votação de liderança para a rodada %d ===" % proxima_rodada)
    atual = self.lider
    barrado = atual if atual is not None and getattr(self, "lider_sequencia", 0) >= MAX_RODADAS_LIDER_CONSECUTIVAS else None
    self.contexto_votacao = {"rodada": proxima_rodada, "barrado": barrado}
    votos = []
    for pid in self.cfg["ordem"]:
        f = self.turno(pid, proxima_rodada - 1, tipo_fala="votacao")
        votos.append({"votante": pid, "texto": f["texto"], "status": f["status"], "fala": f["n"]})
    self.contexto_votacao = None
    vencedor = apurar_lideranca(self, votos, proxima_rodada)
    if inicial:
        pendente = getattr(self, "extra_inicial_pendente", None)
        if pendente:
            extra, justificativa = pendente["extra"], pendente["justificativa"]
            indicado = pendente["lider"]
            if indicado == vencedor:
                self._registrar_extra_liberado("início da sessão", extra, justificativa, lider=vencedor)
                dizer("   >>> EXTRA LIBERADO pelo líder eleito %s: US$ %s | %s" % (vencedor, extra, justificativa))
            else:
                _evento(self, {"tipo": "extra_recusado", "origem": "início da sessão", "lider": indicado,
                               "valor_pedido_usd": str(extra), "justificativa": justificativa,
                               "motivo": "o participante indicado não foi eleito líder da rodada 1"})
                dizer("   (extra inicial recusado: %s não foi eleito líder)" % indicado)
            self.extra_inicial_pendente = None
    return vencedor


def processar_poderes(self, pid, fala_n, texto, lider_na_fala, rodada, tipo_fala):
    for linha in texto.splitlines():
        limpa = linha.strip()
        m = RE_PEDIR_NIVEL.match(linha)
        if m:
            pedido = m.group(1).strip()
            # o líder também pode escrever: PEDIR_NIVEL: grok => grok-4.7/high
            mm = re.match(r"^(\w+)\s*=>\s*(.+)$", pedido)
            if mm:
                alvo = normalizar_participante(self, mm.group(1)) or mm.group(1)
                vigente = None if tipo_fala in ("proposta", "votacao") else lider_na_fala
                aplicar_pedido_nivel(self, pid, alvo, mm.group(2), fala_n, vigente)
            elif self.cfg.get("niveis"):
                aplicar_pedido_nivel(self, pid, pid, pedido, fala_n, lider_na_fala)
            continue
        m = RE_DEFINIR_NIVEL.match(linha)
        if m:
            alvo = normalizar_participante(self, m.group(1)) or m.group(1)
            vigente = None if tipo_fala in ("proposta", "votacao") else lider_na_fala
            aplicar_pedido_nivel(self, pid, alvo, m.group(2), fala_n, vigente)
            continue
        m = RE_RODADAS.match(limpa)
        if m:
            n = int(m.group(1))
            erro = None
            if lider_na_fala is None or pid != lider_na_fala or tipo_fala in ("proposta", "votacao"):
                erro = "somente o líder vigente pode definir o número de rodadas"
            elif n < 1 or n < max(1, rodada):
                erro = "o número precisa incluir pelo menos a rodada atual"
            elif self.modo == "camara" and n * len(self.cfg["ordem"]) > getattr(self, "limite_turnos_fixo", 10 ** 9):
                erro = "o pedido passa do limite máximo de turnos da câmara"
            elif n > int((self.cfg.get("lideranca") or {}).get("max_rodadas", 100)):
                erro = "o pedido passa do máximo de rodadas permitido"
            antes = getattr(self, "rodadas_definidas", None) or getattr(self, "rodadas", None)
            _evento(self, {"tipo": "rodadas_recusadas" if erro else "rodadas_definidas", "autor": pid,
                           "fala": fala_n, "rodada": rodada, "anterior": antes, "novo": n, "motivo": erro})
            if erro:
                dizer("   (DEFINIR_RODADAS recusado: %s)" % erro)
            else:
                self.rodadas_definidas = n
                if self.modo == "debate":
                    self.rodadas = n
                dizer("   >>> O líder %s definiu o total de rodadas: %d" % (pid, n))
            continue
        if getattr(self, "eleicao_ativa", False):
            poder = None
            if RE_LIBERAR.match(linha):
                poder = "LIBERAR_EXTRA"
            elif RE_SAIR_GLOBAL.match(linha):
                poder = "SAIR_DA_CAMARA"
            if poder and (lider_na_fala is None or pid != lider_na_fala or tipo_fala in ("proposta", "votacao")):
                _evento(self, {"tipo": "poder_recusado", "autor": pid, "poder": poder, "fala": fala_n,
                               "lider_vigente": lider_na_fala})
                dizer("   (%s de %s recusado: somente o líder vigente pode usar esse poder)" % (poder, pid))


RE_SAIR_GLOBAL = RE_SAIR


_turno_base_v12 = Seminario.turno
_montar_prompt_base_v12 = Seminario.montar_prompt


def montar_prompt_v12(self, pid, rodada, pedido_resumo=False):
    tipo = getattr(self, "tipo_turno_atual", "fala")
    imagens = imagens_atuais(self)
    self.imagens_turno = imagens
    if tipo in ("proposta", "votacao"):
        contexto_salvo = getattr(self, "contexto_camara", None)
        self.contexto_camara = None
        try:
            base = _montar_prompt_base_v12(self, pid, rodada, False)
        finally:
            self.contexto_camara = contexto_salvo
        marcador = "\n\nÉ a sua vez, "
        corte = base.rfind(marcador)
        if corte >= 0:
            base = base[:corte]
        if tipo == "proposta":
            especial = ("[TURNO DE PROPOSTA | %s]\nApresente sua proposta de abertura para esta sessão, com evidências. "
                        "Escreva numa linha própria EVIDENCIA: <prova ou motivo verificável>. "
                        "Os participantes votarão na melhor proposta." % pid)
        else:
            cv = getattr(self, "contexto_votacao", None) or {}
            candidatos = [p for p in self.cfg["ordem"] if p != pid and p != cv.get("barrado")]
            especial = ("[TURNO DE VOTAÇÃO | %s]\nVote no líder da rodada %s, escolhendo a melhor proposta ou ideia "
                        "sustentada por evidências. Não vote em você mesmo (%s). Candidatos possíveis: %s. "
                        "Responda somente com uma linha: VOTO_LIDER: <nome> | <justificativa pelos critérios>"
                        % (pid, cv.get("rodada"), pid, ", ".join(candidatos)))
            if cv.get("barrado"):
                especial += "\nImpedido nesta votação por 3 rodadas consecutivas: %s." % cv["barrado"]
        return base + "\n\n" + especial
    base = _montar_prompt_base_v12(self, pid, rodada, pedido_resumo)
    caps = instrucoes_capacidades(self, pid, imagens)
    if caps:
        corte = base.find("\n\n")
        # as instruções de capacidade ficam junto às instruções do papel
        if corte >= 0:
            base = base[:corte] + "\n\n" + caps + base[corte:]
        else:
            base += "\n\n" + caps
    return base


def turno_v12(self, pid, rodada, tipo_fala="fala"):
    self.tipo_turno_atual = tipo_fala
    self._rodada_preparo = rodada
    try:
        if self.cfg.get("niveis") and pid in self.cfg["niveis"]:
            pass
        if getattr(self, "modo", "debate") is not None and pid == "deepseek":
            if self.cfg.get("niveis"):
                preparar_deepseek(self)
        return _turno_base_v12(self, pid, rodada, tipo_fala)
    finally:
        self.tipo_turno_atual = "fala"


Seminario.montar_prompt = montar_prompt_v12
Seminario.turno = turno_v12



def mock_texto_eleicao(pid, prompt):
    # Somente o trecho final do prompt indica que o turno atual é de proposta ou votação.
    linhas = prompt.splitlines()
    ultimo = -1
    tipo = None
    for i, linha in enumerate(linhas):
        if linha.startswith("[TURNO DE PROPOSTA | ") and linha.endswith("]"):
            ultimo, tipo = i, "proposta"
        elif linha.startswith("[TURNO DE VOTAÇÃO | ") and linha.endswith("]"):
            ultimo, tipo = i, "votacao"
    if ultimo < 0:
        return None
    trecho = "\n".join(linhas[ultimo:])
    if "\n\nÉ a sua vez, " in trecho:
        return None
    forcado = os.environ.get("SEMINARIO_MOCK_%s_%s" % (pid.upper(), tipo.upper()))
    if forcado:
        return forcado
    if tipo == "proposta":
        return "[SIMULADO] %s: proponho começar pela leitura da missão e dividir o trabalho.\nEVIDENCIA: o plano permite revisar o resultado em cada rodada." % pid
    m = re.search(r"Candidatos possíveis: (.*?)\. Responda", trecho)
    candidatos = [x.strip() for x in m.group(1).split(",")] if m else []
    candidatos = [x for x in candidatos if x and x != pid]
    if not candidatos:
        return "[SIMULADO] Sem candidato disponível."
    return "VOTO_LIDER: %s | [SIMULADO] melhor proposta, sustentada por evidências" % candidatos[0]


def mcp_mock_chamadas(corpo):
    if corpo["messages"][-1].get("role") == "tool":
        return []
    ferramentas = [t.get("function", {}).get("name", "") for t in corpo.get("tools") or []]
    mcp = [n for n in ferramentas if n.startswith("mcp_")]
    if not mcp:
        return []
    return [{"id": "call_mock_mcp", "type": "function",
             "function": {"name": mcp[0], "arguments": json.dumps({"texto": "teste simulado"})}}]


def descrever_evento(r):
    t = r.get("tipo")
    if t == "voto_lider":
        return "Voto para a rodada %s: %s -> %s | justificativa: %s | %s" % (
            r.get("rodada_eleita"), r.get("votante"), r.get("candidato") or "?",
            r.get("justificativa") or "(sem justificativa)",
            "válido" if r.get("valido") else "descartado (%s)" % r.get("motivo_descarte"))
    if t == "apuracao_lider":
        return "Apuração para a rodada %s: %s | vencedor: %s | critério: %s" % (
            r.get("rodada_eleita"), ", ".join("%s=%s" % kv for kv in (r.get("contagem") or {}).items()),
            r.get("vencedor"), r.get("criterio"))
    if t == "lider_impedido":
        return "Impedimento: %s liderou %s rodadas consecutivas e não pode liderar a rodada %s; volta a ser elegível na rodada %s." % (
            r.get("participante"), r.get("rodadas_consecutivas"), r.get("rodada"), r.get("volta_a_ser_elegivel_na_rodada"))
    if t == "troca_lider":
        return "Troca de liderança na rodada %s: %s -> %s." % (r.get("rodada"), r.get("anterior") or "nenhum", r.get("novo"))
    if t == "lider_mantido":
        return "Liderança mantida na rodada %s: %s (%s rodada(s) consecutiva(s))." % (
            r.get("rodada"), r.get("lider"), r.get("rodadas_consecutivas"))
    dados = {k: v for k, v in r.items() if k not in ("hash", "hash_anterior", "seq", "tipo", "quando_utc", "quando_cuiaba")}
    return "%s: %s" % (t, json.dumps(dados, ensure_ascii=False))


# Mantém a liberação condicional: o extra só é usado quando o DeepSeek precisa.
# Antes de trocar de líder, um pedido ainda pendente do líder vigente é processado
# somente se alguma chamada do DeepSeek tiver sido bloqueada pelo orçamento.
_eleger_base_v12 = eleger


def eleger(self, proxima_rodada):
    if proxima_rodada > 1 and self.lider:
        f = self._ultima_fala_lider()
        if f and f["n"] not in self.extras_usados_fala and any(RE_LIBERAR.match(l) for l in f["texto"].splitlines()):
            houve = False
            ep = 0
            regs = self.registro.ler()
            for r in regs:
                if r.get("tipo") == "orcamento_recusa":
                    ep = r["seq"]
            fs = next((r["seq"] for r in regs if r.get("tipo") == "turno" and r.get("fala") == f["n"]), 0)
            # Uma recusa anterior também conta: o líder pode ter respondido a ela.
            if ep:
                ult_extra = max([r["seq"] for r in regs if r.get("tipo") == "extra_liberado"] or [0])
                houve = ep > ult_extra
            if houve:
                self._tentar_extra_meio_sessao(proxima_rodada - 1)
    marca = len(self.falas)
    vencedor = _eleger_base_v12(self, proxima_rodada)
    self.eleicao_bloqueada_orcamento = any(
        f["pid"] == "deepseek" and f["status"] != "OK" and "orçamento insuficiente" in f["texto"]
        for f in self.falas[marca:])
    return vencedor


if __name__ == "__main__":
    sys.exit(main())
