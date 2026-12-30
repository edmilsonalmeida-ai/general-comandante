#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seminário ao vivo do SUPERLAB: debate entre GPT (Codex CLI), Grok (Grok CLI) e DeepSeek (API).

Somente biblioteca padrão do Python 3. Tudo em UTF-8 explícito.
A chave do DeepSeek é lida apenas da variável de ambiente DEEPSEEK_API_KEY e nunca é gravada.
"""
import argparse
import datetime as dt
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

VERSAO = "1.1.0"
GENESE = "0" * 64
ENV_CHAVE = "DEEPSEEK_API_KEY"
ENV_ZIP = "SEMINARIO_ZIP_PASS"
AQUI = os.path.dirname(os.path.abspath(__file__))

# Regras de orçamento fixas no código (não podem ser alteradas por opção ou configuração).
TETO_BASE_PADRAO = Decimal("0.05")
TETO_BASE_MAXIMO = Decimal("0.05")
EXTRA_MAXIMO = Decimal("1.00")
TETO_ABSOLUTO = Decimal("1.05")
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

    def __init__(self, pasta):
        self.pasta = pasta
        self.caminho = os.path.join(pasta, "sessao.jsonl")
        self.cabeca = os.path.join(pasta, "sessao.cabeca.json")
        self.trava = os.path.join(pasta, "sessao.lock")

    def _ler_linhas(self):
        if not os.path.exists(self.caminho):
            return []
        with open(self.caminho, "r", encoding="utf-8") as f:
            return [l for l in f.read().split("\n") if l.strip()]

    def verificar(self):
        registros = []
        anterior = GENESE
        for i, linha in enumerate(self._ler_linhas(), start=1):
            try:
                reg = json.loads(linha)
            except ValueError:
                return False, registros, "linha %d não é JSON válido" % i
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
        if os.path.exists(self.cabeca):
            try:
                with open(self.cabeca, "r", encoding="utf-8") as f:
                    cab = json.load(f)
            except ValueError:
                return False, registros, "arquivo de cabeça ilegível"
            if cab.get("registros", 0) > len(registros):
                return False, registros, "o registro tem menos linhas do que a cabeça indica (linhas finais apagadas?)"
            if cab.get("registros", 0) == len(registros) and cab.get("ultimo_hash") != anterior:
                return False, registros, "a cabeça não confere com o último hash"
        return True, registros, "íntegro"

    def ler(self):
        ok, registros, motivo = self.verificar()
        if not ok:
            raise ErroSeminario("REGISTRO ADULTERADO OU CORROMPIDO: " + motivo)
        return registros

    def acrescentar(self, dados):
        with TravaArquivo(self.trava):
            registros = self.ler()
            anterior = registros[-1]["hash"] if registros else GENESE
            reg = dict(dados)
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

    def cabe(self, corpo_bytes):
        pior = self.pior_caso(corpo_bytes)
        registros = self.registro.ler()
        est = self.estado(registros)
        teto, _ = self.teto_efetivo(registros)
        return est["comprometido"] + pior <= teto, pior, est, teto

    def reservar(self, chamada, corpo_bytes, contexto):
        with TravaArquivo(self.registro.trava + ".orcamento"):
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
        if uso and isinstance(uso.get("prompt_tokens"), int) and isinstance(uso.get("completion_tokens"), int):
            custo = (Decimal(uso["prompt_tokens"]) * self.preco_entrada +
                     Decimal(uso["completion_tokens"]) * self.preco_saida) / Decimal(1000000)
            base = "usage da API, tarifado pelo preço de pico sem cache"
        else:
            custo = reserva
            base = "sem usage: mantida a reserva integral (" + motivo + ")"
        custo = custo.quantize(Decimal("0.000000001"), rounding=ROUND_UP)
        self.registro.acrescentar({
            "tipo": "orcamento_liquidacao", "chamada": chamada, "custo_usd": str(custo),
            "reserva_usd": str(reserva), "usage": uso, "base": base,
            "fim_utc": agora()[0], "fim_cuiaba": agora()[1],
        })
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


def executar_cli(part, prompt, timeout, pasta_tmp, cwd=None, camara=None):
    res = Resultado()
    comando = list(part["comando"])
    arquivo_prompt = None
    limite = int(part.get("limite_prompt_argv_chars", 20000))
    if part.get("prompt_via") == "argv" and len(prompt) > limite and part.get("comando_prompt_longo"):
        fd, arquivo_prompt = tempfile.mkstemp(prefix="prompt-", suffix=".txt", dir=pasta_tmp)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prompt)
        comando = list(part["comando_prompt_longo"])
    comando = [c.replace("{prompt}", prompt).replace("{prompt_file}", arquivo_prompt or "").replace("{camara}", camara or "") for c in comando]
    ambiente = dict(os.environ)
    ambiente.pop(ENV_CHAVE, None)
    ambiente.pop(ENV_ZIP, None)
    ambiente["PYTHONIOENCODING"] = "utf-8"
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


def _http_post(url, corpo_bytes, chave, timeout):
    req = urllib.request.Request(url, data=corpo_bytes, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("Authorization", "Bearer " + chave)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace"), None
    except urllib.error.HTTPError as e:
        try:
            corpo = e.read().decode("utf-8", errors="replace")
        except Exception:
            corpo = ""
        return e.code, corpo, None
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
    if "pedido de RESUMO PARCIAL" in prompt:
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
        part = self.cfg["participantes"][pid]
        pedido_resumo = tipo_fala == "resumo"
        prompt = self.montar_prompt(pid, rodada, pedido_resumo)
        ini_utc, ini_cuiaba = agora()
        rotulo = part["nome"] + (" (resumo do líder)" if pedido_resumo else "")
        dizer("\n--- Rodada %d | %s ---" % (rodada, rotulo))
        timeout = float(self.cfg.get("timeout_turno_s", 240))
        orc_info = None
        if part["tipo"] == "api":
            res, orc_info = self._turno_deepseek(part, prompt, timeout, rodada)
        elif self.mock:
            res = cli_mock(pid, part["nome"], prompt, falhar=pid in self.args.simular_falha)
            if self.modo == "camara" and res.ok and pid not in self.args.simular_falha:
                mock_editar_camara(pid, self.camara, len(self.falas) + 1)
        else:
            if self.modo == "camara":
                part = self._part_camara(pid, part)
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
        self.registro.acrescentar(registro)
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
                return f
        return None

    def _tentar_extra_meio_sessao(self, rodada):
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
        if motivo:
            self.registro.acrescentar({
                "tipo": "extra_recusado", "origem": "meio da sessão", "lider": self.lider, "fala_lider": fala["n"],
                "valor_pedido_usd": str(valor), "justificativa": justificativa, "motivo": motivo,
                "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
            })
            dizer("   (pedido LIBERAR_EXTRA do líder recusado: %s)" % motivo)
            return False
        self.registro.acrescentar({
            "tipo": "extra_liberado", "origem": "meio da sessão", "lider": self.lider, "fala_lider": fala["n"],
            "valor_usd": str(valor), "justificativa": justificativa, "rodada": rodada,
            "quando_utc": agora()[0], "quando_cuiaba": agora()[1],
        })
        teto, extra = self.orcamento.teto_efetivo()
        dizer("   >>> EXTRA LIBERADO pelo líder %s: US$ %s | %s. Teto efetivo agora: US$ %s (extra total US$ %s)"
              % (self.lider, valor, justificativa, teto, extra))
        return True

    def _turno_deepseek(self, part, prompt, timeout, rodada):
        cfg_ds = self.cfg["deepseek"]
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
            "tema": self.cfg["tema"], "lider": self.lider, "ordem": ordem, "rodadas": rodadas,
            "regra_encerramento": self.cfg.get("regra_encerramento"),
            "resumo_a_cada": resumo_a_cada,
            "teto_base_usd_deepseek": str(teto_base), "origem_teto": origem_teto,
            "teto_absoluto_usd": str(TETO_ABSOLUTO), "extra_maximo_usd": str(EXTRA_MAXIMO),
            "max_tokens_deepseek": cfg_ds["max_tokens"], "precos": precos,
            "inicio_utc": ini_utc, "inicio_cuiaba": ini_cuiaba,
        })
        if extra_inicial > 0:
            self.registro.acrescentar({
                "tipo": "extra_liberado", "origem": "início da sessão", "lider": self.lider,
                "valor_usd": str(extra_inicial), "justificativa": justificativa_extra,
                "quando_utc": ini_utc, "quando_cuiaba": ini_cuiaba,
            })
        teto_ef, extra = self.orcamento.teto_efetivo()
        dizer("=" * 70)
        dizer("SEMINÁRIO AO VIVO DO SUPERLAB  (%s)" % ("MODO SIMULADO, sem rede" if self.mock else "AO VIVO"))
        dizer("Tema: %s" % self.cfg["tema"])
        dizer("Líder da sessão: %s | Ordem: %s | Rodadas: %d" % (self.lider, " -> ".join(ordem), rodadas))
        dizer("Teto base do DeepSeek nesta sessão: US$ %s (origem: %s)" % (teto_base, origem_teto))
        dizer("Teto efetivo do DeepSeek: US$ %s | extra liberado: US$ %s | teto absoluto fixo: US$ %s"
              % (teto_ef, extra, TETO_ABSOLUTO))
        if extra_inicial > 0:
            dizer("EXTRA LIBERADO pelo líder %s no início: US$ %s | %s" % (self.lider, extra_inicial, justificativa_extra))
        if resumo_a_cada:
            dizer("Resumo parcial: o líder escreve um resumo a cada %d rodada(s)." % resumo_a_cada)
        dizer("=" * 70)

        mod = self.cfg["moderador"]
        nomes = ", ".join(self.cfg["participantes"][p]["nome"] for p in ordem)
        abertura = mod["abertura"].format(
            tema=self.cfg["tema"], participantes=nomes, lider=self.lider, rodadas=rodadas,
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

        for rodada in range(1, rodadas + 1):
            for pid in ordem:
                self.turno(pid, rodada)
            if resumo_a_cada and rodada % resumo_a_cada == 0:
                self.turno(self.lider, rodada, tipo_fala="resumo")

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
    for nome in (ENV_CHAVE, ENV_ZIP):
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
            for s in segredos:
                if s in dados:
                    achados.append(os.path.relpath(caminho, pasta))
    return achados


def gerar_conversa(registros, pasta):
    inicio = next((r for r in registros if r.get("tipo") == "inicio"), {})
    fim = next((r for r in registros if r.get("tipo") == "fim"), {})
    ferramentas_da_fala = {}
    for r in registros:
        if r.get("tipo") == "ferramenta":
            ferramentas_da_fala.setdefault(r.get("fala"), []).append(r)
    l = []
    l.append("# Conversa completa — Seminário ao vivo")
    l.append("")
    l.append("## Resumo (preencher)")
    l.append("")
    l.append("- Tema: %s" % inicio.get("tema", ""))
    l.append("- Modo: %s" % inicio.get("modo", ""))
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
        "extra_liberado", "extra_recusado", "saida_da_camara", "snapshot_truncado", "ferramenta")]
    if not especiais:
        l.append("- Nenhum truncamento, resumo parcial, bloqueio de orçamento ou liberação de extra.")
    for r in especiais:
        l.append("- seq %d | %s | %s" % (r["seq"], r["tipo"], json.dumps(
            {k: v for k, v in r.items() if k not in ("hash", "hash_anterior", "seq", "tipo")}, ensure_ascii=False)))
    l.append("")
    l.append("## Conversa (verbatim, em ordem cronológica)")
    for r in registros:
        if r.get("tipo") != "turno":
            continue
        l.append("")
        l.append("### Fala %d — Rodada %s — %s — %s" % (r["fala"], r["rodada"], r["nome"], r["status"]))
        l.append("")
        l.append("- Início: %s (UTC) | %s (Cuiabá)" % (r["inicio_utc"], r["inicio_cuiaba"]))
        l.append("- Fim: %s (UTC) | %s (Cuiabá)" % (r["fim_utc"], r["fim_cuiaba"]))
        l.append("")
        l.append(r["texto"])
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
        proc = subprocess.run([sete, "a", "-tzip", "-mem=AES256", "-p" + senha, destino] + alvos,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        zip_info = "ZIP AES-256 gerado: seminario-sessao.zip" if proc.returncode == 0 else \
            "falha ao gerar ZIP (código %s)" % proc.returncode
    elif not sete:
        zip_info = "ZIP não gerado: 7-Zip não encontrado."
    else:
        zip_info = "ZIP não gerado: variável %s não definida." % ENV_ZIP
    if varrer_segredos(pasta):
        raise ErroSeminario("EXPORTAÇÃO ABORTADA: valor de segredo encontrado após a exportação.")
    return zip_info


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


def carregar_config(caminho):
    with open(caminho, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    for pid in cfg["ordem"]:
        if pid not in cfg["participantes"]:
            raise ErroSeminario("Participante da ordem não configurado: " + pid)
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
    return teto, origem, extra, justificativa, lider


def verificar_revogada(cfg, pasta_base, mock, mock_status):
    chave = os.environ.get(ENV_CHAVE, "")
    if not chave and not mock:
        raise ErroSeminario("Defina %s com a chave já revogada antes de verificar." % ENV_CHAVE)
    os.makedirs(pasta_base, exist_ok=True)
    pasta = os.path.join(pasta_base, "revogacao-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    os.makedirs(pasta)
    registro = Registro(pasta)
    ds = cfg["deepseek"]
    corpo = {"model": ds["modelo"], "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1, "stream": False}
    corpo_bytes = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    ini = agora()
    if mock:
        status, texto, erro = mock_status, json.dumps({"error": {"message": "Authentication Fails (simulado)"}}), None
    else:
        status, texto, erro = _http_post(ds["url"], corpo_bytes, chave, 60)
    fim = agora()
    revogada = status == 401
    registro.acrescentar({
        "tipo": "verificacao_revogacao",
        "inicio_utc": ini[0], "inicio_cuiaba": ini[1], "fim_utc": fim[0], "fim_cuiaba": fim[1],
        "requisicao_bruta": {"url": ds["url"], "metodo": "POST",
                             "cabecalhos": {"Content-Type": "application/json", "Authorization": "[REMOVIDO]"},
                             "corpo": corpo},
        "resposta_bruta": {"status": status, "corpo": texto, "erro": erro},
        "status_http": status, "revogada_confirmada": revogada, "modo": "simulado" if mock else "real",
        "sha256": {"requisicao": sha256_texto(corpo_bytes.decode("utf-8")), "resposta": sha256_texto(texto or "")},
    })
    if varrer_segredos(pasta):
        raise ErroSeminario("Valor de segredo encontrado no registro de revogação.")
    dizer("Verificação de revogação: HTTP %s -> %s" % (status, "chave REVOGADA confirmada (401)" if revogada
                                                    else "NÃO confirmada (esperado 401)"))
    dizer("Registro: %s" % os.path.join(pasta, "sessao.jsonl"))
    return 0 if revogada else 2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seminário ao vivo do SUPERLAB (GPT, Grok e DeepSeek).")
    ap.add_argument("comando", nargs="?", default="rodar", choices=["rodar", "verify-revoked", "verificar-registro"])
    ap.add_argument("--config", default=os.path.join(AQUI, "seminario_config.json"))
    ap.add_argument("--mock", action="store_true", help="simula os três participantes, sem rede")
    ap.add_argument("--teto-usd", default=None, help="teto base do DeepSeek nesta sessão (padrão 0.05; máximo 0.05)")
    ap.add_argument("--extra-usd", default=None, help="extra liberado pelo líder no início (máximo 1.00)")
    ap.add_argument("--lider", default=None, help="participante líder da sessão (gpt, grok ou deepseek)")
    ap.add_argument("--justificativa-extra", default=None, help="obrigatória quando o extra é maior que zero")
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
            ok, regs, motivo = Registro(args.registro).verificar()
            dizer("Registro %s: %s (%d registros)" % (args.registro, "ÍNTEGRO" if ok else "ADULTERADO", len(regs)))
            if not ok:
                dizer("Motivo: " + motivo)
            return 0 if ok else 3
        if args.comando == "verify-revoked":
            return verificar_revogada(cfg, base, args.mock, args.mock_status)

        validar_precos(cfg)
        teto, origem, extra, justificativa, lider = resolver_orcamento(cfg, args)
        rodadas = args.rodadas if args.rodadas is not None else int(cfg.get("rodadas", 3))
        if rodadas < 1:
            raise ErroSeminario("O número de rodadas precisa ser pelo menos 1.")
        resumo = args.resumo_a_cada if args.resumo_a_cada is not None else cfg.get("resumo_a_cada")
        if resumo is not None and int(resumo) < 1:
            raise ErroSeminario("--resumo-a-cada precisa ser pelo menos 1.")
        resumo = int(resumo) if resumo else None
        os.makedirs(base, exist_ok=True)
        pasta = os.path.join(base, ("simulado-" if args.mock else "aovivo-") + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        os.makedirs(pasta)
        sem = Seminario(cfg, args, pasta, args.mock, lider)
        mf = args.max_ferramentas_por_turno if args.max_ferramentas_por_turno is not None else int(cfg.get("ferramentas", {}).get("max_ferramentas_por_turno", 15))
        if mf < 0:
            raise ErroSeminario("--max-ferramentas-por-turno não pode ser negativo.")
        sem.max_ferramentas = mf
        modo = args.modo or cfg.get("modo", "camara")
        if modo == "debate":
            sem.executar(teto, origem, extra, justificativa, rodadas, resumo)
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
                    conteudo = MISSAO_PADRAO.format(tema=cfg["tema"], lider=lider)
                with open(missao_path, "w", encoding="utf-8") as f:
                    f.write(conteudo)
            sem.modo = "camara"
            sem.camara = camara
            tempo = args.tempo_max_min if args.tempo_max_min is not None else float(cfg_c.get("tempo_max_min", 60))
            max_turnos = args.max_turnos if args.max_turnos is not None else int(cfg_c.get("max_turnos", 30))
            if tempo <= 0 or max_turnos < 1:
                raise ErroSeminario("Tempo máximo e máximo de turnos precisam ser positivos.")
            sem.executar_camara(teto, origem, extra, justificativa, max_turnos, tempo, resumo)
            produto = empacotar_produto(camara, pasta)
            dizer("Produto da câmara: %s" % produto)
        zip_info = exportar(pasta, sem.registro)
        dizer("Pasta da sessão: %s" % pasta)
        if modo != "debate":
            dizer("Câmara: %s" % sem.camara)
        dizer("Arquivos: sessao.jsonl, conversa-completa.md, manifest.json")
        dizer(zip_info)
        return 0
    except ErroSeminario as e:
        dizer("ERRO: %s" % e)
        return 2



# ================================================================ MODO CÂMARA
import difflib
import zipfile

RE_SAIR = re.compile(r"^\s*SAIR_DA_CAMARA:\s*(.*?)\s*$")
IGNORAR_DIRS = {"__pycache__", ".git"}


def _part_camara_cfg(cfg, pid):
    return (cfg.get("camara", {}).get("participantes", {}) or {}).get(pid)


def estado_camara(camara):
    """Árvore de arquivos com SHA-256 e conteúdo de texto (para diffs)."""
    estado = {}
    for raiz, dirs, arquivos in os.walk(camara):
        dirs[:] = sorted(d for d in dirs if d not in IGNORAR_DIRS)
        for a in sorted(arquivos):
            caminho = os.path.join(raiz, a)
            rel = os.path.relpath(caminho, camara).replace(os.sep, "/")
            try:
                with open(caminho, "rb") as f:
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
    self.registro.acrescentar({
        "tipo": "inicio", "versao": VERSAO, "modo": "camara", "simulacao": self.mock,
        "tema": self.cfg["tema"], "lider": self.lider, "ordem": ordem,
        "max_turnos": max_turnos, "tempo_max_min": tempo_max_min, "camara": camara,
        "resumo_a_cada": resumo_a_cada,
        "teto_base_usd_deepseek": str(teto_base), "origem_teto": origem_teto,
        "teto_absoluto_usd": str(TETO_ABSOLUTO), "extra_maximo_usd": str(EXTRA_MAXIMO),
        "max_tokens_deepseek": cfg_ds["max_tokens"], "precos": precos,
        "inicio_utc": ini_utc, "inicio_cuiaba": ini_cuiaba,
    })
    if extra_inicial > 0:
        self.registro.acrescentar({
            "tipo": "extra_liberado", "origem": "início da sessão", "lider": self.lider,
            "valor_usd": str(extra_inicial), "justificativa": justificativa_extra,
            "quando_utc": ini_utc, "quando_cuiaba": ini_cuiaba,
        })
    teto_ef, extra = self.orcamento.teto_efetivo()
    dizer("=" * 70)
    dizer("CÂMARA DO TEMPO — SUPERTEST AO VIVO DO SUPERLAB (%s)" % ("MODO SIMULADO, sem rede" if self.mock else "AO VIVO"))
    dizer("Câmara: %s" % camara)
    dizer("Tema: %s" % self.cfg["tema"])
    dizer("Líder da sessão: %s | Ordem: %s | Máximo de turnos: %d | Tempo máximo: %s min"
          % (self.lider, " -> ".join(ordem), max_turnos, tempo_max_min))
    dizer("Teto base do DeepSeek nesta sessão: US$ %s (origem: %s)" % (teto_base, origem_teto))
    dizer("Teto efetivo do DeepSeek: US$ %s | extra liberado: US$ %s | teto absoluto fixo: US$ %s"
          % (teto_ef, extra, TETO_ABSOLUTO))
    if extra_inicial > 0:
        dizer("EXTRA LIBERADO pelo líder %s no início: US$ %s | %s" % (self.lider, extra_inicial, justificativa_extra))
    dizer("=" * 70)

    with open(os.path.join(camara, "MISSAO.md"), "r", encoding="utf-8") as f:
        missao = f.read()
    mod = self.cfg["moderador"]
    abertura = ("A câmara foi fechada. Missão:\n\n" + missao.strip() +
                "\n\nTodos os participantes podem usar ferramentas. Os participantes entram e só saem com um resultado. O líder (%s) encerra escrevendo "
                "SAIR_DA_CAMARA: <motivo>. Limites: orçamento do DeepSeek, %s minutos e %d turnos."
                % (self.lider, tempo_max_min, max_turnos))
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
    historico_diffs = []  # (fala, pid, mudancas, diff, teste)
    ultimo_turno_deepseek = 0
    motivo_saida = None
    turno = 0
    rodada = 1
    while True:
        if turno >= max_turnos:
            motivo_saida = "limite de turnos atingido (%d)" % max_turnos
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
    ambiente = dict(os.environ)
    ambiente.pop(ENV_CHAVE, None)
    ambiente.pop(ENV_ZIP, None)
    ambiente["PYTHONIOENCODING"] = "utf-8"
    try:
        p = subprocess.run(cmd, cwd=camara, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding="utf-8", errors="replace", timeout=float(cfg_c.get("timeout_teste_s", 120)),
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
    destino = os.path.join(pasta, "produto-camara.zip")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for raiz, dirs, arquivos in os.walk(camara):
            dirs[:] = sorted(d for d in dirs if d not in IGNORAR_DIRS)
            for a in sorted(arquivos):
                caminho = os.path.join(raiz, a)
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


def _http_get(url, timeout, limite_bytes=2000000):
    if not (url.startswith("http://") or url.startswith("https://")):
        return "RECUSADO: só são aceitas URLs http:// ou https://"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (seminario-superlab)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            dados = resp.read(limite_bytes)
            tipo = resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return "HTTP %s ao abrir %s" % (e.code, url)
    except Exception as e:
        return "Falha ao abrir %s: %s: %s" % (url, type(e).__name__, e)
    texto = dados.decode("utf-8", errors="replace")
    if "html" in tipo.lower() or "<html" in texto[:2000].lower():
        texto = extrair_texto(texto)
    return texto


def executar_ferramenta(nome, args, camara, cfg_f, mock=False):
    limite = int(cfg_f.get("limite_saida_ferramenta_chars", 8000))
    try:
        if nome == "executar_comando":
            comando = str(args.get("comando", ""))
            if os.name == "nt":
                cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando]
            else:
                cmd = ["sh", "-c", comando]
            ambiente = dict(os.environ)
            ambiente.pop(ENV_CHAVE, None)
            ambiente.pop(ENV_ZIP, None)
            ambiente["PYTHONIOENCODING"] = "utf-8"
            try:
                p = subprocess.run(cmd, cwd=camara, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   encoding="utf-8", errors="replace", env=ambiente,
                                   timeout=float(cfg_f.get("timeout_comando_s", 120)))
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
            for raiz, dirs, arquivos in os.walk(alvo):
                dirs[:] = sorted(d for d in dirs if d not in IGNORAR_DIRS)
                for a in sorted(arquivos):
                    c = os.path.join(raiz, a)
                    itens.append("%s (%d bytes)" % (os.path.relpath(c, os.path.realpath(camara)).replace(os.sep, "/"), os.path.getsize(c)))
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
    cfg_ds = self.cfg["deepseek"]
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
            corpo["tools"] = FERRAMENTAS_DEEPSEEK
            corpo["tool_choice"] = "auto"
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
        mensagens.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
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
    if self.modo == "camara" and self.cfg.get("ferramentas", {}).get("deepseek_ferramentas", True):
        return _turno_deepseek_ferramentas(self, part, prompt, timeout, rodada)
    return _turno_deepseek_original(self, part, prompt, timeout, rodada)


Seminario._turno_deepseek = _turno_deepseek_roteador


if __name__ == "__main__":
    sys.exit(main())
