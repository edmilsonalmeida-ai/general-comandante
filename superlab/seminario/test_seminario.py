# -*- coding: utf-8 -*-
"""Testes do seminário ao vivo. Somente modo simulado (--mock): nenhuma rede, nenhum gasto."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(AQUI, "seminario.py")
CONFIG = os.path.join(AQUI, "seminario_config.json")
sys.path.insert(0, AQUI)
import seminario  # noqa: E402

CHAVE_FALSA = "sk-chave-falsa-de-teste-123456"


def rodar(args, env_extra=None, cwd=None):
    env = dict(os.environ)
    env.pop("DEEPSEEK_API_KEY", None)
    env.pop("SEMINARIO_ZIP_PASS", None)
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, SCRIPT] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          encoding="utf-8", errors="replace", env=env, cwd=cwd or AQUI, timeout=300)


def sessoes(pasta):
    return sorted(os.path.join(pasta, d) for d in os.listdir(pasta) if os.path.isdir(os.path.join(pasta, d)))


def registros(pasta_sessao):
    with open(os.path.join(pasta_sessao, "sessao.jsonl"), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="teste-seminario-")
        self.saida = os.path.join(self.tmp, "sessoes")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def config_alterada(self, fn):
        with open(CONFIG, encoding="utf-8") as f:
            c = json.load(f)
        fn(c)
        caminho = os.path.join(self.tmp, "config.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False)
        return caminho

    def camara(self, nome="camara"):
        return os.path.join(self.tmp, nome)


class TestDebate(Base):
    def test_transcricao_completa_e_em_ordem(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "2", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        todos = [r for r in registros(s) if r["tipo"] == "turno"]
        turnos = [t for t in todos if t["tipo_fala"] not in ("proposta", "votacao")]
        self.assertEqual([t["falante"] for t in turnos],
                         ["moderador", "gpt", "grok", "deepseek", "gpt", "grok", "deepseek"])
        self.assertEqual([t["fala"] for t in todos], list(range(1, len(todos) + 1)))
        self.assertEqual(len(todos), 16)
        conversa = ler(os.path.join(s, "conversa-completa.md"))
        posicoes = [conversa.index("### Fala %d " % t["fala"]) for t in todos]
        self.assertEqual(posicoes, sorted(posicoes))
        for t in todos:
            self.assertIn(t["texto"], conversa)
            for campo in ("inicio_utc", "fim_utc", "inicio_cuiaba", "fim_cuiaba", "prompt_enviado", "saida_bruta"):
                self.assertIn(campo, t)
            self.assertEqual(t["sha256"]["prompt_enviado"], seminario.sha256_texto(t["prompt_enviado"]))
        # o prompt de cada turno contém as falas anteriores
        self.assertIn(turnos[1]["texto"], turnos[3]["prompt_enviado"])
        self.assertTrue(os.path.exists(os.path.join(s, "manifest.json")))

    def test_participante_com_falha_nao_para_o_debate(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "2", "--saida", self.saida, "--simular-falha", "grok"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        turnos = [r for r in registros(sessoes(self.saida)[0]) if r["tipo"] == "turno"]
        groks = [t for t in turnos if t["falante"] == "grok"]
        self.assertTrue(all(t["status"] == "FALHOU" for t in groks))
        self.assertEqual(len([t for t in turnos if t["tipo_fala"] not in ("proposta", "votacao")]), 7)
        self.assertTrue(all(t["status"] == "OK" for t in turnos if t["falante"] != "grok"))
        self.assertIn("FALHOU", p.stdout)

    def test_resumo_a_cada_n_rodadas(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "3", "--resumo-a-cada", "1", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(sessoes(self.saida)[0])
        self.assertEqual(len([r for r in regs if r["tipo"] == "resumo_parcial"]), 3)
        depois = [r for r in regs if r["tipo"] == "turno" and r["falante"] == "grok"][-1]
        self.assertIn("RESUMO PARCIAL DO DEBATE", depois["prompt_enviado"])
        self.assertNotIn("TRANSCRIÇÃO COMPLETA ATÉ AGORA", depois["prompt_enviado"])

    def test_truncamento_registrado(self):
        cfg = self.config_alterada(lambda c: c.update({"limite_transcricao_chars": 300}))
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "2", "--saida", self.saida, "--config", cfg])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(any(r["tipo"] == "truncamento" for r in registros(sessoes(self.saida)[0])))


class TestOrcamento(Base):
    def test_orcamento_bloqueia_antes_do_envio(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "2", "--saida", self.saida, "--teto-usd", "0.002"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(sessoes(self.saida)[0])
        recusas = [r for r in regs if r["tipo"] == "orcamento_recusa"]
        self.assertTrue(recusas)
        ds = [r for r in regs if r["tipo"] == "turno" and r["falante"] == "deepseek"]
        bloqueados = [t for t in ds if t["status"] == "FALHOU"]
        self.assertTrue(bloqueados)
        for t in bloqueados:
            self.assertFalse(t["requisicao_bruta"]["enviada"])
            self.assertIsNone(t["resposta_bruta"])
        # o debate continua depois do bloqueio
        self.assertEqual(len([t for t in regs if t["tipo"] == "turno" and t["tipo_fala"] not in ("proposta", "votacao")]), 7)

    def test_queda_no_meio_da_reserva_falha_fechada(self):
        pasta = os.path.join(self.tmp, "sessao")
        os.makedirs(pasta)
        reg = seminario.Registro(pasta)
        orc = seminario.Orcamento(reg, "0.05", 0.30, 1.20, 1500)
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida],
                  env_extra={"SEMINARIO_TEST_CRASH": "apos_reserva"})
        self.assertEqual(p.returncode, 86, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        regs = registros(s)
        reservas = [r for r in regs if r["tipo"] == "orcamento_reserva"]
        self.assertEqual(len(reservas), 1)
        self.assertFalse([r for r in regs if r["tipo"] == "orcamento_liquidacao"])
        est = seminario.Orcamento.estado(regs)
        self.assertEqual(est["reservas_abertas"], 1)
        self.assertEqual(est["comprometido"], seminario.Decimal(reservas[0]["reserva_usd"]))
        self.assertGreater(est["comprometido"], 0)

    def test_adulteracao_detectada(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida])
        self.assertEqual(p.returncode, 0)
        s = sessoes(self.saida)[0]
        caminho = os.path.join(s, "sessao.jsonl")
        original = ler(caminho)
        v = rodar(["verificar-registro", "--registro", s])
        self.assertEqual(v.returncode, 0, v.stdout)
        linhas = original.splitlines()
        # altera conteúdo
        adulterada = list(linhas)
        adulterada[2] = adulterada[2].replace("SIMULADO", "ADULTERADO", 1)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("\n".join(adulterada) + "\n")
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        # apaga uma linha do meio
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas[:3] + linhas[4:]) + "\n")
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        # apaga a última linha
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas[:-1]) + "\n")
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(original)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 0)

    def test_chave_nunca_aparece_nas_saidas(self):
        p = rodar(["--mock", "--modo", "camara", "--camara", self.camara(), "--max-turnos", "3", "--saida", self.saida],
                  env_extra={"DEEPSEEK_API_KEY": CHAVE_FALSA, "SEMINARIO_ZIP_PASS": "senha-zip-de-teste"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn(CHAVE_FALSA, p.stdout + p.stderr)
        for raiz in (self.saida, self.camara()):
            for base, _, arqs in os.walk(raiz):
                for a in arqs:
                    with open(os.path.join(base, a), "rb") as f:
                        dados = f.read()
                    self.assertNotIn(CHAVE_FALSA.encode(), dados, a)
                    self.assertNotIn(b"senha-zip-de-teste", dados, a)
        regs = registros(sessoes(self.saida)[0])
        for r in regs:
            req = r.get("requisicao_bruta")
            if req:
                self.assertEqual(req["cabecalhos"]["Authorization"], "[REMOVIDO]")

    def test_exportacao_abortada_se_chave_vazar(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida])
        s = sessoes(self.saida)[0]
        with open(os.path.join(s, "vazamento.txt"), "w", encoding="utf-8") as f:
            f.write("vazou " + CHAVE_FALSA)
        os.environ["DEEPSEEK_API_KEY"] = CHAVE_FALSA
        try:
            with self.assertRaises(seminario.ErroSeminario):
                seminario.exportar(s, seminario.Registro(s))
        finally:
            os.environ.pop("DEEPSEEK_API_KEY", None)

    def test_precos_vencidos_recusam(self):
        cfg = self.config_alterada(lambda c: c["deepseek"]["precos"].update({"consultado_em": "2025-01-01"}))
        p = rodar(["--mock", "--saida", self.saida, "--config", cfg])
        self.assertEqual(p.returncode, 2)
        self.assertIn("Preços do DeepSeek", p.stdout)


class TestTetoExtra(Base):
    def test_teto_absoluto_105_e_base_maxima(self):
        self.assertEqual(seminario.TETO_ABSOLUTO, seminario.Decimal("1.05"))
        p = rodar(["--mock", "--modo", "debate", "--saida", self.saida, "--teto-usd", "0.06"])
        self.assertEqual(p.returncode, 2)
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida,
                   "--extra-usd", "1.00", "--lider", "grok", "--justificativa-extra", "teste do teto"],
                  env_extra={"SEMINARIO_MOCK_GPT_VOTACAO": "VOTO_LIDER: grok | melhor proposta com evidências",
                             "SEMINARIO_MOCK_DEEPSEEK_VOTACAO": "VOTO_LIDER: grok | melhor proposta com evidências"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        fim = [r for r in registros(s) if r["tipo"] == "fim"][0]
        self.assertEqual(fim["teto_efetivo_usd_deepseek"], "1.05")
        self.assertIn("Teto efetivo do DeepSeek: US$ 1.05", p.stdout)
        self.assertIn("Teto efetivo do DeepSeek: US$ 1.05", ler(os.path.join(s, "conversa-completa.md")))
        self.assertIn("Teto base do DeepSeek nesta sessão: US$ 0.05", p.stdout)

    def test_recusa_extra_acima_de_1(self):
        p = rodar(["--mock", "--saida", self.saida, "--extra-usd", "1.01", "--lider", "gpt",
                   "--justificativa-extra", "x"])
        self.assertEqual(p.returncode, 2)
        self.assertIn("extra não pode passar", p.stdout)

    def test_justificativa_obrigatoria(self):
        p = rodar(["--mock", "--saida", self.saida, "--extra-usd", "0.10", "--lider", "gpt"])
        self.assertEqual(p.returncode, 2)
        self.assertIn("justificativa", p.stdout)

    def test_extra_liberado_no_meio_da_sessao(self):
        texto = "Precisamos continuar.\nLIBERAR_EXTRA: 0.10 | faltam testes para concluir"
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "3", "--saida", self.saida, "--teto-usd", "0.002"],
                  env_extra={"SEMINARIO_MOCK_GPT_TEXTO": texto, "SEMINARIO_MOCK_GROK_PROPOSTA": "Proposta sem anexos.", "SEMINARIO_MOCK_GROK_VOTACAO": "VOTO_LIDER: gpt | melhor proposta com evidências"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        regs = registros(s)
        extras = [r for r in regs if r["tipo"] == "extra_liberado"]
        self.assertTrue(extras, p.stdout)
        self.assertEqual(extras[0]["origem"], "meio da sessão")
        self.assertEqual(extras[0]["lider"], "gpt")
        self.assertIn("EXTRA LIBERADO", p.stdout)
        fim = [r for r in regs if r["tipo"] == "fim"][0]
        self.assertEqual(fim["teto_efetivo_usd_deepseek"], "0.102")
        # depois da liberação houve chamada enviada
        seq_extra = extras[0]["seq"]
        self.assertTrue([r for r in regs if r["tipo"] == "orcamento_reserva" and r["seq"] > seq_extra])
        conversa = ler(os.path.join(s, "conversa-completa.md"))
        self.assertIn("faltam testes para concluir", conversa)
        self.assertIn("custo real", conversa)

    def test_extra_no_meio_acima_de_1_recusado(self):
        texto = "LIBERAR_EXTRA: 1.50 | demais"
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "2", "--saida", self.saida, "--teto-usd", "0.002"],
                  env_extra={"SEMINARIO_MOCK_GPT_TEXTO": texto, "SEMINARIO_MOCK_GROK_PROPOSTA": "Proposta sem anexos.", "SEMINARIO_MOCK_GROK_VOTACAO": "VOTO_LIDER: gpt | melhor proposta com evidências"})
        regs = registros(sessoes(self.saida)[0])
        self.assertFalse([r for r in regs if r["tipo"] == "extra_liberado"])
        self.assertTrue([r for r in regs if r["tipo"] == "extra_recusado"])


class TestCamara(Base):
    def test_camara_captura_diffs_e_produto(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "6", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(os.path.exists(os.path.join(cam, "MISSAO.md")))
        s = sessoes(self.saida)[0]
        regs = registros(s)
        self.assertEqual(regs[0]["modo"], "camara")
        depois = [r for r in regs if r["tipo"] == "camara_depois_turno"]
        self.assertEqual(len(depois), 6)
        gpt = [r for r in depois if r["participante"] == "gpt"]
        self.assertTrue(any(m["arquivo"] == "plugin_deepseek.py" for r in gpt for m in r["mudancas"]))
        self.assertTrue(any("contribuição do GPT" in r["diff"] for r in gpt))
        self.assertTrue(any(m["arquivo"] == "revisao_deepseek.md" for r in depois if r["participante"] == "deepseek"
                            for m in r["mudancas"]))
        self.assertTrue(os.path.exists(os.path.join(s, "produto-camara.zip")))
        import zipfile
        with zipfile.ZipFile(os.path.join(s, "produto-camara.zip")) as z:
            self.assertIn("MISSAO.md", z.namelist())
            self.assertIn("revisao_deepseek.md", z.namelist())
        self.assertIn("Motivo da saída: limite de turnos atingido (6)", ler(os.path.join(s, "conversa-completa.md")))

    def test_sinal_de_saida_do_lider(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "12", "--saida", self.saida],
                  env_extra={"SEMINARIO_MOCK_GPT_TEXTO": "Concluímos.\nSAIR_DA_CAMARA: resultado pronto e testado"})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(sessoes(self.saida)[0])
        saidas = [r for r in regs if r["tipo"] == "saida_da_camara"]
        self.assertEqual(len(saidas), 1)
        self.assertEqual(saidas[0]["motivo"], "resultado pronto e testado")
        fim = [r for r in regs if r["tipo"] == "fim"][0]
        self.assertEqual(fim["turnos"], 1)
        self.assertIn("SAIR_DA_CAMARA", p.stdout)

    def test_sinal_de_saida_em_arquivo_do_lider(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "12", "--saida", self.saida],
                  env_extra={"SEMINARIO_MOCK_SAIDA_TURNO": "SAIR_DA_CAMARA: pronto pelo arquivo",
                             "SEMINARIO_MOCK_SAIDA_FALA": "8"})
        regs = registros(sessoes(self.saida)[0])
        self.assertEqual(len([r for r in regs if r["tipo"] == "saida_da_camara"]), 1)

    def test_sinal_de_saida_de_nao_lider_ignorado(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "4", "--saida", self.saida, "--lider", "gpt"],
                  env_extra={"SEMINARIO_MOCK_GROK_TEXTO": "SAIR_DA_CAMARA: quero sair"})
        regs = registros(sessoes(self.saida)[0])
        self.assertFalse([r for r in regs if r["tipo"] == "saida_da_camara"])

    def test_deepseek_ferramentas_registradas_e_fuga_de_caminho_recusada(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "3", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        regs = registros(s)
        ferr = [r for r in regs if r["tipo"] == "ferramenta"]
        nomes = [f["ferramenta"] for f in ferr]
        for esperado in ("listar_arquivos", "escrever_arquivo", "ler_arquivo", "executar_comando"):
            self.assertIn(esperado, nomes)
        fuga = [f for f in ferr if f["ferramenta"] == "ler_arquivo"][0]
        self.assertIn("RECUSADO", fuga["resultado"])
        self.assertTrue(os.path.exists(os.path.join(cam, "revisao_deepseek.md")))
        etapas = [r for r in regs if r["tipo"] == "deepseek_etapa"]
        self.assertGreaterEqual(len(etapas), 2)
        reservas = [r for r in regs if r["tipo"] == "orcamento_reserva"]
        self.assertGreaterEqual(len(reservas), 2)  # cada ida à API dentro do turno reserva orçamento
        conversa = ler(os.path.join(s, "conversa-completa.md"))
        self.assertIn("Ferramenta usada por DeepSeek: escrever_arquivo", conversa)
        self.assertIn("RECUSADO", conversa)

    def test_limite_de_ferramentas_por_turno(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "3", "--saida", self.saida,
                   "--max-ferramentas-por-turno", "2"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        ferr = [r for r in registros(sessoes(self.saida)[0]) if r["tipo"] == "ferramenta"]
        self.assertTrue(any("limite de 2 ferramentas" in f["resultado"] for f in ferr))
        self.assertEqual(len([f for f in ferr if not f["resultado"].startswith("RECUSADO: limite")]), 2)

    def test_caminhos_fora_da_camara(self):
        cam = self.camara()
        os.makedirs(cam)
        with open(os.path.join(self.tmp, "segredo.txt"), "w", encoding="utf-8") as f:
            f.write("fora")
        for ruim in ("../segredo.txt", os.path.join(self.tmp, "segredo.txt"), "sub/../../segredo.txt"):
            with self.assertRaises(seminario.ErroSeminario):
                seminario.caminho_na_camara(cam, ruim)
            self.assertIn("RECUSADO", seminario.executar_ferramenta("ler_arquivo", {"caminho": ruim}, cam, {}, mock=True))
        self.assertIn("RECUSADO", seminario.executar_ferramenta(
            "escrever_arquivo", {"caminho": "../invasao.txt", "conteudo": "x"}, cam, {}, mock=True))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "invasao.txt")))
        self.assertTrue(seminario.caminho_na_camara(cam, "ok/arquivo.txt").startswith(os.path.realpath(cam)))

    def test_modo_debate_continua_disponivel(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida])
        self.assertEqual(p.returncode, 0)
        self.assertIn("SEMINÁRIO AO VIVO", p.stdout)

    def test_verify_revoked_simulado(self):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[0]
        p = rodar(["verify-revoked", "--mock", "--registro", s])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = rodar(["verify-revoked", "--mock", "--mock-status", "200", "--registro", s])
        self.assertEqual(p.returncode, 2)



import argparse
import base64
import contextlib
import io
import struct
import zipfile
from unittest import mock


SERVIDOR_MCP_FALSO = r'''
import json, os, sys
log = os.environ.get("MCP_TESTE_LOG")
def registrar(x):
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
registrar({"inicio": os.getpid(), "cwd": os.getcwd(), "tem_deepseek": "DEEPSEEK_API_KEY" in os.environ})
for linha in sys.stdin:
    m = json.loads(linha)
    if "id" not in m:
        continue
    metodo = m.get("method")
    params = m.get("params") or {}
    if metodo == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
             "serverInfo": {"name": "falso", "version": "1"}}
    elif metodo == "tools/list":
        if not params.get("cursor"):
            r = {"tools": [{"name": "consultar", "description": "Consulta simulada",
                            "inputSchema": {"type": "object", "properties": {"texto": {"type": "string"}}}}],
                 "nextCursor": "2"}
        else:
            r = {"tools": [{"name": "bloqueada", "description": "Nao expor",
                            "inputSchema": {"type": "object", "properties": {}}}]}
    elif metodo == "tools/call":
        r = {"content": [{"type": "text", "text": "resposta MCP: " + str((params.get("arguments") or {}).get("texto"))}]}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "erro"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}, ensure_ascii=False), flush=True)
registrar({"fim": os.getpid()})
'''


def criar_png(caminho):
    dados = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    with open(caminho, "wb") as f:
        f.write(dados)


class TestExtensoes(Base):
    def sessao(self, args=(), env=None, cfg=None):
        a = ["--mock", "--saida", self.saida] + list(args)
        if cfg:
            a += ["--config", cfg]
        p = rodar(a, env_extra=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[-1]
        return p, registros(s), ler(os.path.join(s, "conversa-completa.md"))

    def novo(self):
        with open(CONFIG, encoding="utf-8") as f:
            c = json.load(f)
        pasta = tempfile.mkdtemp(dir=self.tmp)
        args = argparse.Namespace(simular_falha=[], imagens=None)
        sem = seminario.Seminario(c, args, pasta, True, c["lider"])
        sem.registro.acrescentar({"tipo": "inicio", "modo": "teste unitário"})
        sem.orcamento = seminario.Orcamento(sem.registro, "0.05", 0.3, 1.2, 1500)
        sem.rodadas = 3
        return sem

    def apurar(self, sem, pares, rodada):
        votos = [{"votante": a, "texto": "VOTO_LIDER: %s | proposta melhor, com evidência" % b,
                  "status": "OK", "fala": None} for a, b in pares]
        with contextlib.redirect_stdout(io.StringIO()):
            return seminario.apurar_lideranca(sem, votos, rodada)

    def test_limite_tres_rodadas_e_retorno_da_elegibilidade(self):
        p, regs, conversa = self.sessao(["--modo", "debate", "--rodadas", "5"])
        ap = [r for r in regs if r["tipo"] == "apuracao_lider"]
        self.assertEqual([r["vencedor"] for r in ap], ["gpt", "gpt", "gpt", "grok", "gpt"])
        ban = [r for r in regs if r["tipo"] == "lider_impedido"]
        self.assertEqual(len(ban), 1)
        self.assertEqual((ban[0]["participante"], ban[0]["rodada"]), ("gpt", 4))
        # Votos explícitos para o candidato impedido são descartados.
        sem = self.novo()
        sem.lider = "gpt"
        sem.lider_sequencia = 3
        self.assertEqual(self.apurar(sem, [("grok", "gpt"), ("deepseek", "gpt"), ("gpt", "grok")], 4), "grok")
        descartados = [r for r in sem.registro.ler() if r["tipo"] == "voto_lider" and r["candidato"] == "gpt"]
        self.assertEqual(len(descartados), 2)
        self.assertTrue(all(not r["valido"] for r in descartados))
        self.assertEqual(self.apurar(sem, [("grok", "gpt"), ("deepseek", "gpt")], 5), "gpt")
        self.assertTrue(any(r["tipo"] == "voto_lider" and r["rodada_eleita"] == 5
                            and r["candidato"] == "gpt" and r["valido"] for r in regs))
        for trecho in ("IMPEDIMENTO", "APURAÇÃO", "TROCA DE LIDERANÇA"):
            self.assertIn(trecho, p.stdout)
        for trecho in ("Impedimento: gpt", "Apuração para a rodada 4", "justificativa:", "Troca de liderança na rodada 5"):
            self.assertIn(trecho, conversa)
        propostas = [r for r in regs if r["tipo"] == "turno" and r["tipo_fala"] == "proposta"]
        self.assertEqual([r["falante"] for r in propostas], ["gpt", "grok", "deepseek"])
        self.assertTrue(all(r["lider_no_turno"] is None for r in propostas))

    def test_votacao_na_camara(self):
        p, regs, _ = self.sessao(["--camara", self.camara(), "--max-turnos", "7"])
        ap = [r for r in regs if r["tipo"] == "apuracao_lider"]
        self.assertEqual([r["rodada_eleita"] for r in ap], [1, 2, 3])
        votos = [r for r in regs if r["tipo"] == "voto_lider"]
        self.assertEqual(len(votos), 9)

    def test_voto_em_si_mesmo_recusado(self):
        p, regs, conversa = self.sessao(
            ["--modo", "debate", "--rodadas", "1"],
            env={"SEMINARIO_MOCK_GPT_VOTACAO": "VOTO_LIDER: gpt | eu sou o melhor",
                 "SEMINARIO_MOCK_GROK_VOTACAO": "VOTO_LIDER: deepseek | trouxe evidências",
                 "SEMINARIO_MOCK_DEEPSEEK_VOTACAO": "VOTO_LIDER: deepseek | voto em mim"})
        v = {r["votante"]: r for r in regs if r["tipo"] == "voto_lider"}
        self.assertFalse(v["gpt"]["valido"])
        self.assertFalse(v["deepseek"]["valido"])
        self.assertTrue(v["grok"]["valido"])
        ap = [r for r in regs if r["tipo"] == "apuracao_lider"][0]
        self.assertEqual(ap["contagem"], {"gpt": 0, "grok": 0, "deepseek": 1})
        self.assertEqual(ap["vencedor"], "deepseek")
        self.assertIn("voto em si mesmo não é permitido", conversa)

    def test_desempates(self):
        sem = self.novo()
        # Sem votos e sem evidências: vale a ordem dos participantes.
        self.assertEqual(self.apurar(sem, [], 1), "gpt")
        sem = self.novo()
        sem.falas = [
            {"n": 1, "pid": "gpt", "status": "OK", "tipo_fala": "proposta", "texto": "EVIDENCIA: primeira prova"},
            {"n": 2, "pid": "deepseek", "status": "OK", "tipo_fala": "proposta", "texto": "EVIDENCIA: segunda prova"},
            {"n": 3, "pid": "grok", "status": "OK", "tipo_fala": "prova", "texto": "apenas uma opinião"},
        ]
        # Empate gpt x deepseek: deepseek tem a evidência mais recente.
        self.assertEqual(self.apurar(sem, [("grok", "gpt"), ("gpt", "deepseek")], 1), "deepseek")
        # Empate sem evidência entre os empatados: mantém o líder atual.
        sem = self.novo()
        sem.lider = "grok"
        sem.lider_sequencia = 1
        self.assertEqual(self.apurar(sem, [], 2), "grok")
        sem = self.novo()
        self.assertEqual(self.apurar(sem, [], 1), "gpt")

    def test_poderes_somente_do_lider_vigente(self):
        sem = self.novo()
        sem.modo = "debate"
        sem.rodadas = 3
        sem.lider = "gpt"
        with contextlib.redirect_stdout(io.StringIO()):
            seminario.processar_poderes(sem, "gpt", 1, "DEFINIR_RODADAS: 5\nDEFINIR_NIVEL: grok | grok-4.7/xhigh", "gpt", 1, "fala")
            self.assertEqual(sem.rodadas, 5)
            self.assertEqual(seminario._niveis(sem)["grok"]["modelo"], "grok-4.7")
            sem.lider = "deepseek"
            seminario.processar_poderes(
                sem, "gpt", 2,
                "DEFINIR_RODADAS: 9\nDEFINIR_NIVEL: grok | grok-4.5/low\nLIBERAR_EXTRA: 0.1 | teste\nSAIR_DA_CAMARA: fim",
                "deepseek", 2, "fala")
        self.assertEqual(sem.rodadas, 5)
        self.assertEqual(seminario._niveis(sem)["grok"]["modelo"], "grok-4.7")
        recusados = [r for r in sem.registro.ler() if r["tipo"] in ("rodadas_recusadas", "nivel_recusado", "poder_recusado")]
        self.assertEqual(len(recusados), 4)

    def test_extra_inicial_recusado_se_indicado_nao_for_eleito(self):
        p, regs, _ = self.sessao(["--modo", "debate", "--rodadas", "1", "--extra-usd", "0.20",
                                  "--lider", "grok", "--justificativa-extra", "testes adicionais"])
        self.assertFalse([r for r in regs if r["tipo"] == "extra_liberado"])
        self.assertTrue([r for r in regs if r["tipo"] == "extra_recusado"])

    def test_pedido_de_nivel_aplica_no_proximo_turno(self):
        p, regs, conversa = self.sessao(
            ["--modo", "debate", "--rodadas", "2"],
            env={"SEMINARIO_MOCK_DEEPSEEK_TEXTO": "Vou aprofundar.\nPEDIR_NIVEL: deepseek-v4-pro/high",
                 "SEMINARIO_MOCK_GPT_TEXTO": "PEDIR_NIVEL: gpt-6.3-astra/xhigh"})
        gpt = [r for r in regs if r["tipo"] == "turno" and r["falante"] == "gpt" and r["tipo_fala"] in ("fala", "votacao")]
        self.assertEqual(gpt[0]["nivel"]["modelo"], "gpt-6.2-sol")
        self.assertEqual(gpt[1]["nivel"]["modelo"], "gpt-6.2-sol")
        self.assertEqual(gpt[2]["nivel"]["modelo"], "gpt-6.3-astra")
        self.assertIn("gpt-6.3-astra", gpt[2]["argumentos_nivel_e_imagens"])
        ds = [r for r in regs if r["tipo"] == "turno" and r["falante"] == "deepseek" and r["tipo_fala"] == "fala"]
        corpo = ds[1]["requisicao_bruta"]["corpo"]
        self.assertEqual(corpo["model"], "deepseek-v4-pro")
        self.assertEqual(corpo["thinking"], {"type": "enabled"})
        self.assertEqual(corpo["reasoning_effort"], "high")
        chamada = ds[1]["orcamento"]["chamada"]
        reserva = [r for r in regs if r["tipo"] == "orcamento_reserva" and r["chamada"] == chamada][0]
        esperado = (seminario.Decimal(reserva["bytes_payload"]) * seminario.Decimal("1.32") +
                    seminario.Decimal(6000) * seminario.Decimal("3.96")) / seminario.Decimal(1000000)
        self.assertGreaterEqual(seminario.Decimal(reserva["reserva_usd"]), esperado.quantize(seminario.Decimal("0.000000001")))
        self.assertIn("nivel_escolhido", conversa)
        self.assertIn("PEDIR_NIVEL", ds[0]["prompt_enviado"])

    def test_deepseek_reasoner_e_retorno_por_orcamento(self):
        sem = self.novo()
        with contextlib.redirect_stdout(io.StringIO()):
            seminario.aplicar_pedido_nivel(sem, "deepseek", "deepseek", "deepseek-reasoner/low", 1, "gpt")
            seminario.preparar_deepseek(sem)
        ativo = seminario._cfg_ds_ativa(sem)
        self.assertEqual(ativo["modelo"], "deepseek-flash")
        self.assertEqual(ativo["_parametros"], {"thinking": {"type": "enabled"}, "reasoning_effort": "low"})
        self.assertEqual(sem.orcamento.preco_saida, seminario.Decimal("1.2"))
        with contextlib.redirect_stdout(io.StringIO()):
            seminario.aplicar_pedido_nivel(sem, "deepseek", "deepseek", "modelo-inexistente/max", 2, "gpt")
            sem.orcamento.teto_base = seminario.Decimal("0.01")
            seminario.aplicar_pedido_nivel(sem, "deepseek", "deepseek", "deepseek-v4-pro/max", 3, "gpt")
            seminario.preparar_deepseek(sem)
        tipos = [r["tipo"] for r in sem.registro.ler()]
        self.assertIn("nivel_recusado", tipos)
        self.assertIn("nivel_fallback", tipos)
        self.assertEqual(seminario._cfg_ds_ativa(sem)["modelo"], "deepseek-flash")

    def test_raciocinio_devolvido_nas_chamadas_de_ferramentas(self):
        sem = self.novo()
        sem.modo = "camara"
        sem.camara = self.camara()
        os.makedirs(sem.camara)
        enviados = []

        def transporte(corpo_bytes):
            corpo = json.loads(corpo_bytes.decode("utf-8"))
            enviados.append(corpo)
            if len(enviados) == 1:
                msg = {"role": "assistant", "content": "", "reasoning_content": "raciocínio simulado",
                       "tool_calls": [{"id": "1", "type": "function",
                                       "function": {"name": "listar_arquivos", "arguments": "{}"}}]}
            else:
                msg = {"role": "assistant", "content": "concluído"}
            return 200, json.dumps({"choices": [{"message": msg}],
                                    "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}), None

        sem.transporte = transporte
        with contextlib.redirect_stdout(io.StringIO()):
            sem.turno("deepseek", 1)
        self.assertEqual(len(enviados), 2)
        self.assertEqual(enviados[1]["messages"][2]["reasoning_content"], "raciocínio simulado")

    def test_mcp_lista_chama_registra_e_encerra(self):
        servidor = os.path.join(self.tmp, "servidor_mcp.py")
        with open(servidor, "w", encoding="utf-8") as f:
            f.write(SERVIDOR_MCP_FALSO)
        log = os.path.join(self.tmp, "mcp.log")

        def alterar(c):
            c["mcp_servers"] = [{"nome": "falso", "comando": ["{python}", servidor],
                                "iniciar_no_mock": True, "env": {"MCP_TESTE_LOG": log},
                                "ferramentas_simuladas": ["consultar"],
                                "ferramentas_bloqueadas": ["bloqueada"]}]
        p, regs, conversa = self.sessao(["--camara", self.camara(), "--max-turnos", "3"],
                                        cfg=self.config_alterada(alterar))
        # No modo simulado o servidor MCP nunca é iniciado, mesmo com iniciar_no_mock.
        self.assertFalse([r for r in regs if r["tipo"] == "mcp_iniciado"])
        ign = [r for r in regs if r["tipo"] == "mcp_ignorado"]
        self.assertEqual(len(ign), 1)
        self.assertTrue(ign[0]["simulado"])
        chamadas = [r for r in regs if r["tipo"] == "mcp_chamada"]
        self.assertTrue(chamadas)
        self.assertIn("[SIMULADO] MCP", chamadas[0]["resultado"])
        self.assertIn("[SIMULADO] MCP", conversa)
        self.assertFalse(os.path.exists(log))

    def test_mcp_debate_e_encerramento_em_erro(self):
        sem = self.novo()
        servidor = os.path.join(self.tmp, "servidor_mcp.py")
        with open(servidor, "w", encoding="utf-8") as f:
            f.write(SERVIDOR_MCP_FALSO)
        log = os.path.join(self.tmp, "mcp-debate.log")
        sem.cfg["mcp_servers"] = [{"nome": "falso", "comando": ["{python}", servidor], "iniciar_no_mock": True,
                                   "ferramentas_simuladas": ["consultar"], "env": {"MCP_TESTE_LOG": log}}]
        with contextlib.redirect_stdout(io.StringIO()):
            sem.iniciar_mcp()
            try:
                sem.lider = "gpt"
                fala = sem.turno("deepseek", 1)
                recusa = seminario.chamar_mcp(sem, "mcp_falso_consultar", {"texto": "coordia"})
            finally:
                sem.encerrar_mcp()
        self.assertEqual(fala["status"], "OK")
        self.assertIn("RECUSADO", recusa)
        self.assertEqual(sem.mcp, [])
        self.assertFalse(os.path.exists(log))
        self.assertEqual(len([r for r in sem.registro.ler() if r["tipo"] == "mcp_chamada"]), 2)

    def test_mcp_real_lista_chama_e_encerra_fora_do_mock(self):
        """Fora do modo simulado, o cliente MCP stdio continua funcionando (servidor falso local, sem rede)."""
        sem = self.novo()
        sem.mock = False
        servidor = os.path.join(self.tmp, "servidor_mcp.py")
        with open(servidor, "w", encoding="utf-8") as f:
            f.write(SERVIDOR_MCP_FALSO)
        log = os.path.join(self.tmp, "mcp-real.log")
        sem.cfg["mcp_servers"] = [{"nome": "falso", "comando": ["{python}", servidor],
                                   "env": {"MCP_TESTE_LOG": log}, "ferramentas_bloqueadas": ["bloqueada"]}]
        with contextlib.redirect_stdout(io.StringIO()):
            sem.iniciar_mcp()
            try:
                regs = sem.registro.ler()
                ini = [r for r in regs if r["tipo"] == "mcp_iniciado"]
                self.assertEqual(len(ini), 1)
                self.assertEqual([f["ferramenta"] for f in ini[0]["ferramentas"]], ["consultar"])
                resposta = seminario.chamar_mcp(sem, "mcp_falso_consultar", {"texto": "oi"})
                self.assertIn("resposta MCP: oi", resposta)
            finally:
                sem.encerrar_mcp()
        self.assertIsNotNone(sem.mcp[0].proc.poll())
        linhas = [json.loads(x) for x in ler(log).splitlines()]
        self.assertFalse(linhas[0]["tem_deepseek"])
        self.assertEqual(len([r for r in sem.registro.ler() if r["tipo"] == "mcp_encerrado"]), 1)

    def test_mcp_configuracao_proibida(self):
        for servidor in (
            {"nome": "neon", "comando": ["servidor", "wandering-dream-30529528"]},
            {"nome": "CoorDIA", "comando": ["servidor"]},
            {"nome": "github", "comando": ["servidor"], "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "valor-falso"}},
        ):
            cfg = self.config_alterada(lambda c, x=servidor: c.update({"mcp_servers": [x]}))
            p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida, "--config", cfg])
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)

    def test_mcp_ausente_registra_falha(self):
        cfg = self.config_alterada(lambda c: c.update({"mcp_servers": [
            {"nome": "ausente", "comando": [os.path.join(self.tmp, "nao-existe")], "iniciar_no_mock": True}]}))
        p, regs, _ = self.sessao(["--modo", "debate", "--rodadas", "1"], cfg=cfg)
        # No modo simulado o servidor ausente nem é tentado.
        self.assertTrue([r for r in regs if r["tipo"] == "mcp_ignorado"])
        self.assertFalse([r for r in regs if r["tipo"] == "mcp_falhou"])

    def test_documentos_imagens_e_confinamento(self):
        cam = self.camara()
        os.makedirs(cam)
        def usar(nome, **args):
            return seminario.executar_ferramenta(nome, args, cam, {}, mock=True)
        for nome, conteudo in (("a.txt", "texto simples"), ("a.md", "# título"), ("a.csv", "x;y"), ("a.json", '{"a": 1}')):
            with open(os.path.join(cam, nome), "w", encoding="utf-8") as f:
                f.write(conteudo)
            self.assertTrue(usar("ler_documento", caminho=nome).strip())
        with zipfile.ZipFile(os.path.join(cam, "a.docx"), "w") as z:
            z.writestr("word/document.xml",
                       '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                       '<w:body><w:p><w:r><w:t>Documento de teste</w:t></w:r></w:p></w:body></w:document>')
        self.assertIn("Documento de teste", usar("ler_documento", caminho="a.docx"))
        criar_png(os.path.join(cam, "a.png"))
        with open(os.path.join(cam, "a.pdf"), "wb") as f:
            f.write(b"%PDF-1.4")
        svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'
        with mock.patch.object(seminario.shutil, "which", return_value=None), \
             mock.patch.object(seminario, "_python_tem", return_value=False):
            self.assertIn("INDISPONÍVEL", usar("ler_documento", caminho="a.pdf"))
            desc = usar("descrever_imagem", caminho="a.png")
            self.assertIn('"largura": 1', desc)
            self.assertIn("OCR INDISPONÍVEL", desc)
            criada = usar("criar_imagem", caminho="saida/figura.svg", svg=svg)
            self.assertIn("SVG gravado", criada)
            self.assertIn("PNG INDISPONÍVEL", criada)
        self.assertTrue(os.path.exists(os.path.join(cam, "saida", "figura.svg")))
        for nome, args in (
            ("ler_documento", {"caminho": "../fora.txt"}),
            ("descrever_imagem", {"caminho": "../fora.png"}),
            ("criar_imagem", {"caminho": "../fora.svg", "svg": svg}),
        ):
            self.assertIn("RECUSADO", usar(nome, **args))
        self.assertIn("RECUSADO", usar("criar_imagem", caminho="x.svg",
                                       svg='<svg><image href="file:///etc/passwd"/></svg>'))

    def test_imagens_anexadas_e_produto(self):
        imagem = os.path.join(self.tmp, "entrada.png")
        criar_png(imagem)
        p, regs, conversa = self.sessao(["--camara", self.camara(), "--max-turnos", "3", "--imagens", imagem])
        gpt = [r for r in regs if r["tipo"] == "turno" and r["falante"] == "gpt" and r["tipo_fala"] == "fala"][0]
        anexo = os.path.join(os.path.abspath(self.camara()), "anexos", "entrada.png")
        self.assertTrue(os.path.isfile(anexo))
        self.assertTrue(any(a.startswith("--image=") for a in gpt["argumentos_nivel_e_imagens"]))
        self.assertIn("entrada.png", conversa)
        s = sessoes(self.saida)[-1]
        with zipfile.ZipFile(os.path.join(s, "produto-camara.zip")) as z:
            self.assertIn("anexos/entrada.png", [n.replace("\\", "/") for n in z.namelist()])
        part = {"comando": ["codex", "exec", "-"], "prompt_via": "stdin",
                "_args_extras": ["--model", "gpt-6.2-sol", "--image=" + anexo]}
        falso = mock.Mock()
        falso.communicate.return_value = ("ok", "")
        falso.returncode = 0
        with mock.patch.object(seminario.subprocess, "Popen", return_value=falso) as popen:
            seminario.executar_cli(part, "prompt", 10, self.tmp)
        self.assertEqual(popen.call_args[0][0],
                         ["codex", "exec", "--model", "gpt-6.2-sol", "--image=" + anexo, "-"])







# ============================================================ REGRESSÕES DA AUDITORIA (v1.3.0)
import stat as _stat
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _Manipulador(BaseHTTPRequestHandler):
    rotas = {}

    def do_GET(self):
        alvo = self.rotas.get(self.path)
        if alvo is None:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"pagina local de teste")
            return
        self.send_response(302)
        self.send_header("Location", alvo)
        self.end_headers()

    def log_message(self, *a):
        pass


class TestRegressoesAuditoria(Base):
    def sessao_debate(self, extra=()):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida] + list(extra))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p, sessoes(self.saida)[-1]

    # 1. modo simulado não executa shell, rede nem MCP
    def test_r1_mock_nao_executa_shell(self):
        cam = self.camara()
        os.makedirs(cam)
        marca = os.path.join(cam, "executou.txt")
        saida = seminario.executar_ferramenta("executar_comando", {"comando": "echo oi > executou.txt"}, cam, {}, mock=True)
        self.assertIn("[SIMULADO]", saida)
        self.assertFalse(os.path.exists(marca))
        p = rodar(["--mock", "--modo", "camara", "--camara", cam, "--max-turnos", "3", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(sessoes(self.saida)[-1])
        cmds = [r for r in regs if r["tipo"] == "ferramenta" and r["ferramenta"] == "executar_comando"]
        self.assertTrue(cmds)
        for c in cmds:
            self.assertIn("[SIMULADO]", c["resultado"])
        self.assertFalse(os.path.exists(marca))

    def test_r1_mock_nao_roda_comando_teste(self):
        cam = self.camara()
        os.makedirs(cam)
        cfg = self.config_alterada(lambda c: c["camara"].update({"comando_teste": [sys.executable, "-c",
                                   "open('teste_rodou.txt','w').write('x')"]}))
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "2", "--saida", self.saida, "--config", cfg])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.path.exists(os.path.join(cam, "teste_rodou.txt")))

    # 2. ambiente mínimo
    def test_r2_ambiente_lista_de_permissao(self):
        antigos = {k: os.environ.get(k) for k in ("SEGREDO_QUALQUER_TOKEN", "DEEPSEEK_API_KEY", "AWS_SECRET_ACCESS_KEY")}
        os.environ["SEGREDO_QUALQUER_TOKEN"] = "abc123456"
        os.environ["DEEPSEEK_API_KEY"] = CHAVE_FALSA
        os.environ["AWS_SECRET_ACCESS_KEY"] = "xyz123456"
        try:
            env = seminario._ambiente_limpo()
        finally:
            for k, v in antigos.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        permitidas = {n.upper() for n in seminario.VARIAVEIS_PERMITIDAS}
        for k in env:
            self.assertIn(k.upper(), permitidas, k)
        self.assertNotIn("SEGREDO_QUALQUER_TOKEN", env)
        self.assertNotIn("DEEPSEEK_API_KEY", env)
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", env)
        self.assertEqual(env.get("PYTHONIOENCODING"), "utf-8")
        self.assertIn("PATH", {k.upper() for k in env})

    def test_r2_cli_recebe_ambiente_minimo(self):
        saida = os.path.join(self.tmp, "env.json")
        script = os.path.join(self.tmp, "cli_falso.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("import os, json, sys\nsys.stdin.read()\njson.dump(sorted(os.environ), open(%r, 'w'))\nprint('fala')\n" % saida)
        part = {"comando": [sys.executable, script], "prompt_via": "stdin", "formato_saida": "texto"}
        os.environ["OUTRA_CHAVE_SECRETA"] = "valor-secreto"
        try:
            res = seminario.executar_cli(part, "oi", 30, self.tmp)
        finally:
            os.environ.pop("OUTRA_CHAVE_SECRETA", None)
        self.assertTrue(res.ok, res.erro)
        nomes = {n.upper() for n in json.loads(ler(saida))}
        self.assertNotIn("OUTRA_CHAVE_SECRETA", nomes)
        extras = nomes - {n.upper() for n in seminario.VARIAVEIS_PERMITIDAS} - {"LC_CTYPE"}
        self.assertEqual(extras, set(), extras)

    # 3. preços e usage
    def test_r3_precos_negativos_recusados(self):
        for campo in ("entrada_sem_cache_por_milhao", "saida_por_milhao"):
            cfg = self.config_alterada(lambda c, k=campo: c["deepseek"]["precos"].update({k: -0.3}))
            p = rodar(["--mock", "--saida", self.saida, "--config", cfg])
            self.assertEqual(p.returncode, 2, p.stdout)
            self.assertIn("maior que zero", p.stdout)
        cfg = self.config_alterada(lambda c: c["deepseek"]["precos"].update({"saida_por_milhao": 0}))
        self.assertEqual(rodar(["--mock", "--saida", self.saida, "--config", cfg]).returncode, 2)
        cfg = self.config_alterada(lambda c: c["deepseek"]["precos_por_modelo"]["deepseek-v4-pro"].update(
            {"saida_por_milhao": -1}))
        self.assertEqual(rodar(["--mock", "--saida", self.saida, "--config", cfg]).returncode, 2)

    def _orc(self):
        pasta = tempfile.mkdtemp(dir=self.tmp)
        reg = seminario.Registro(pasta)
        reg.acrescentar({"tipo": "inicio", "modo": "teste unitário"})
        return reg, seminario.Orcamento(reg, "0.05", 0.3, 1.2, 1500)

    def test_r3_liquidar_recusa_usage_negativo_ou_nao_inteiro(self):
        for uso in ({"prompt_tokens": -100, "completion_tokens": 10},
                    {"prompt_tokens": 100, "completion_tokens": -1},
                    {"prompt_tokens": 10.5, "completion_tokens": 3},
                    {"prompt_tokens": "100", "completion_tokens": 3},
                    {"prompt_tokens": True, "completion_tokens": 3},
                    {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": -5}):
            reg, orc = self._orc()
            reserva = Decimal("0.01")
            custo = orc.liquidar("ds-001", reserva, uso, "teste")
            self.assertEqual(custo, reserva, uso)
            self.assertTrue([r for r in reg.ler() if r["tipo"] == "orcamento_usage_invalido"], uso)
        reg, orc = self._orc()
        custo = orc.liquidar("ds-001", Decimal("0.01"), {"prompt_tokens": 1000, "completion_tokens": 100}, "ok")
        self.assertLess(custo, Decimal("0.01"))

    def test_r3_reserva_duplicada_recusada(self):
        reg, orc = self._orc()
        ok, *_ = orc.reservar("ds-001", b"{}", "teste")
        self.assertTrue(ok)
        with self.assertRaises(seminario.ErroSeminario):
            orc.reservar("ds-001", b"{}", "teste")
        reservas = [r for r in reg.ler() if r["tipo"] == "orcamento_reserva"]
        self.assertEqual(len(reservas), 1)
        self.assertEqual(seminario.Orcamento.estado(reg.ler())["comprometido"], Decimal(reservas[0]["reserva_usd"]))

    # 4. extra autorizado
    def test_r4_extra_autorizado(self):
        votos = {"SEMINARIO_MOCK_GROK_PROPOSTA": "Proposta sem anexos.",
                 "SEMINARIO_MOCK_GROK_VOTACAO": "VOTO_LIDER: gpt | melhor proposta com evidências"}
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida])
        self.assertIn("Extra autorizado nesta sessão (o líder decide até este valor): US$ 1.00", p.stdout)
        ini = [r for r in registros(sessoes(self.saida)[-1]) if r["tipo"] == "inicio"][0]
        self.assertEqual(ini["extra_autorizado_usd"], "1.00")
        # extra inicial acima do autorizado é recusado
        p = rodar(["--mock", "--saida", self.saida, "--extra-usd", "0.30", "--lider", "gpt",
                   "--justificativa-extra", "x", "--extra-autorizado-usd", "0.20"])
        self.assertEqual(p.returncode, 2)
        self.assertIn("extra autorizado", p.stdout)
        p = rodar(["--mock", "--saida", self.saida, "--extra-autorizado-usd", "1.01"])
        self.assertEqual(p.returncode, 2)
        # liberação no meio acima do autorizado é recusada
        texto = "LIBERAR_EXTRA: 0.30 | precisamos de mais testes"
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "3", "--saida", self.saida, "--teto-usd", "0.002",
                   "--extra-autorizado-usd", "0.20"],
                  env_extra=dict(votos, SEMINARIO_MOCK_GPT_TEXTO=texto))
        regs = registros(sessoes(self.saida)[-1])
        self.assertFalse([r for r in regs if r["tipo"] == "extra_liberado"])
        rec = [r for r in regs if r["tipo"] == "extra_recusado"]
        self.assertTrue(rec)
        self.assertIn("extra autorizado", rec[0]["motivo"])
        # dentro do autorizado: liberado e ligado por hash ao turno do líder
        texto = "LIBERAR_EXTRA: 0.10 | faltam testes para concluir"
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "3", "--saida", self.saida, "--teto-usd", "0.002",
                   "--extra-autorizado-usd", "0.20"],
                  env_extra=dict(votos, SEMINARIO_MOCK_GPT_TEXTO=texto))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(sessoes(self.saida)[-1])
        extras = [r for r in regs if r["tipo"] == "extra_liberado"]
        self.assertTrue(extras, p.stdout)
        e = extras[0]
        turno = next(r for r in regs if r["seq"] == e["turno_lider_seq"])
        self.assertEqual(turno["tipo"], "turno")
        self.assertEqual(turno["hash"], e["turno_lider_hash"])
        self.assertEqual(turno["falante"], e["lider"])
        self.assertEqual(turno["fala"], e["fala_lider"])
        self.assertEqual(e["extra_autorizado_usd"], "0.20")

    # 5. links simbólicos
    def test_r5_links_simbolicos_nao_seguidos(self):
        fora = os.path.join(self.tmp, "fora")
        os.makedirs(fora)
        with open(os.path.join(fora, "segredo_fora.txt"), "w", encoding="utf-8") as f:
            f.write("CONTEUDO-FORA-DA-CAMARA")
        cam = self.camara()
        os.makedirs(cam)
        os.symlink(os.path.join(fora, "segredo_fora.txt"), os.path.join(cam, "link_arquivo.txt"))
        os.symlink(fora, os.path.join(cam, "link_pasta"))
        estado = seminario.estado_camara(cam)
        self.assertNotIn("link_arquivo.txt", estado)
        self.assertFalse([k for k in estado if k.startswith("link_pasta")])
        self.assertIn("link_arquivo.txt", seminario.LINKS_IGNORADOS)
        self.assertIn("link_pasta", seminario.LINKS_IGNORADOS)
        destino = seminario.empacotar_produto(cam, self.tmp)
        with zipfile.ZipFile(destino) as z:
            nomes = z.namelist()
            for n in nomes:
                self.assertNotIn(b"CONTEUDO-FORA-DA-CAMARA", z.read(n))
        self.assertFalse([n for n in nomes if "link_" in n or "segredo_fora" in n])
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "2", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[-1]
        self.assertTrue([r for r in registros(s) if r["tipo"] == "link_ignorado"])
        with zipfile.ZipFile(os.path.join(s, "produto-camara.zip")) as z:
            self.assertFalse([n for n in z.namelist() if "link_" in n])

    # 6. web
    def _servidor(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Manipulador)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_r6_http_get_bloqueia_internos_e_esquemas(self):
        porta = self._servidor()
        for url in ("http://127.0.0.1:%d/" % porta, "http://localhost:%d/" % porta,
                    "http://[::1]:%d/" % porta, "http://169.254.169.254/latest/meta-data/",
                    "http://10.0.0.1/", "http://192.168.1.1/", "http://172.16.0.1/",
                    "http://[::ffff:127.0.0.1]/", "file:///etc/passwd", "ftp://example.com/", "gopher://x/"):
            r = seminario._http_get(url, 5)
            self.assertTrue(r.startswith("RECUSADO"), (url, r))
        self.assertTrue(seminario._ip_bloqueado("169.254.169.254"))
        self.assertTrue(seminario._ip_bloqueado("fd00:ec2::254"))
        self.assertFalse(seminario._ip_bloqueado("8.8.8.8"))

    def test_r6_redirecionamentos_revalidados_e_limitados(self):
        porta = self._servidor()
        base = "http://127.0.0.1:%d" % porta
        _Manipulador.rotas = {"/publico": "http://169.254.169.254/", "/a": base + "/b", "/b": base + "/a"}
        original = seminario._ip_bloqueado
        # libera só o servidor local de teste, para exercitar a revalidação dos saltos
        seminario._ip_bloqueado = lambda ip: False if ip == "127.0.0.1" else original(ip)
        try:
            r = seminario._http_get(base + "/publico", 5)
            self.assertTrue(r.startswith("RECUSADO"), r)
            self.assertIn("169.254.169.254", r)
            r = seminario._http_get(base + "/a", 5)
            self.assertIn("redirecionamentos", r)
            r = seminario._http_get(base + "/ok", 5)
            self.assertIn("pagina local de teste", r)
        finally:
            seminario._ip_bloqueado = original
            _Manipulador.rotas = {}

    # 7. registro
    def test_r7_cabeca_ausente_vazio_e_divergente(self):
        _, s = self.sessao_debate()
        cab = os.path.join(s, "sessao.cabeca.json")
        led = os.path.join(s, "sessao.jsonl")
        conteudo_cab = ler(cab)
        conteudo_led = ler(led)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 0)
        os.remove(cab)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        with open(cab, "w", encoding="utf-8") as f:
            f.write(conteudo_cab)
        with open(led, "w", encoding="utf-8") as f:
            f.write("")
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        os.remove(led)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        with open(led, "w", encoding="utf-8") as f:
            f.write(conteudo_led)
        c = json.loads(conteudo_cab)
        c["registros"] = c["registros"] + 1
        with open(cab, "w", encoding="utf-8") as f:
            json.dump(c, f)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)
        c["registros"] -= 2
        with open(cab, "w", encoding="utf-8") as f:
            json.dump(c, f)
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)

    def test_r7_testemunha_externa_detecta_reversao(self):
        test = os.path.join(self.tmp, "testemunhas", "{sessao}.json")
        p, s = self.sessao_debate(["--testemunha", test])
        t = test.replace("{sessao}", os.path.basename(s))
        self.assertTrue(os.path.exists(t))
        self.assertEqual(rodar(["verificar-registro", "--registro", s, "--testemunha", t]).returncode, 0)
        linhas = ler(os.path.join(s, "sessao.jsonl")).splitlines()
        cab = json.loads(ler(os.path.join(s, "sessao.cabeca.json")))
        # reversão completa: apaga a última linha e ajusta a cabeça para o novo fim
        with open(os.path.join(s, "sessao.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(linhas[:-1]) + "\n")
        anterior = json.loads(linhas[-2])
        with open(os.path.join(s, "sessao.cabeca.json"), "w", encoding="utf-8") as f:
            json.dump({"registros": anterior["seq"], "ultimo_hash": anterior["hash"]}, f)
        # sem testemunha, a reversão coerente passa; com testemunha, falha
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 0)
        v = rodar(["verificar-registro", "--registro", s, "--testemunha", t])
        self.assertEqual(v.returncode, 3)
        self.assertIn("revertido", v.stdout)
        os.remove(t)
        self.assertEqual(rodar(["verificar-registro", "--registro", s, "--testemunha", t]).returncode, 3)
        # testemunha dentro da pasta da sessão é recusada
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida,
                   "--testemunha", os.path.join(self.saida, "x.json")])
        dentro = rodar(["verificar-registro", "--registro", s, "--testemunha", os.path.join(s, "t.json")])
        self.assertEqual(dentro.returncode, 2)

    # 8. senha do ZIP
    def test_r8_senha_zip_fora_da_linha_de_comando(self):
        _, s = self.sessao_debate()
        senha = "senha-zip-regressao-987"
        chamadas = []
        original = subprocess.Popen

        class Espiao(original):
            def __init__(self, args, *a, **k):
                chamadas.append(list(args) if isinstance(args, (list, tuple)) else [str(args)])
                super().__init__(args, *a, **k)
        subprocess.Popen = Espiao
        os.environ["SEMINARIO_ZIP_PASS"] = senha
        try:
            info = seminario.exportar(s, seminario.Registro(s))
        finally:
            subprocess.Popen = original
            os.environ.pop("SEMINARIO_ZIP_PASS", None)
        self.assertIn("ZIP AES-256 gerado", info)
        self.assertIn("entrada padrão", info)
        self.assertTrue(chamadas)
        for c in chamadas:
            for a in c:
                self.assertNotIn(senha, str(a))
        z = os.path.join(s, "seminario-sessao.zip")
        self.assertEqual(subprocess.run(["7z", "t", "-p" + senha, z], stdout=subprocess.PIPE).returncode, 0)
        self.assertNotEqual(subprocess.run(["7z", "t", "-perrada", z], stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE).returncode, 0)
        self.assertFalse([n for n in os.listdir(tempfile.gettempdir()) if n.startswith("seminario-zip-")])

    # 9. revogação
    def test_r9_revogacao_no_registro_apos_o_fim(self):
        p = rodar(["verify-revoked", "--mock"])
        self.assertEqual(p.returncode, 2)
        _, s = self.sessao_debate()
        antes = len(registros(s))
        p = rodar(["verify-revoked", "--mock", "--registro", s])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        regs = registros(s)
        self.assertEqual(len(regs), antes + 1)
        ev = regs[-1]
        self.assertEqual(ev["tipo"], "verificacao_revogacao")
        self.assertEqual(ev["custo_usd"], 0)
        self.assertTrue(ev["revogada_confirmada"])
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 0)
        self.assertFalse([r for r in regs if r["tipo"] == "orcamento_reserva" and r["seq"] > antes])
        # sessão sem fim: recusada
        linhas = ler(os.path.join(s, "sessao.jsonl")).splitlines()
        regs2 = [json.loads(l) for l in linhas]
        corte = next(i for i, r in enumerate(regs2) if r["tipo"] == "fim")
        with open(os.path.join(s, "sessao.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(linhas[:corte]) + "\n")
        with open(os.path.join(s, "sessao.cabeca.json"), "w", encoding="utf-8") as f:
            json.dump({"registros": regs2[corte - 1]["seq"], "ultimo_hash": regs2[corte - 1]["hash"]}, f)
        p = rodar(["verify-revoked", "--mock", "--registro", s])
        self.assertEqual(p.returncode, 2)
        self.assertIn("depois do fim", p.stdout)

    # 10. prazo
    def test_r10_prazo_limita_operacoes_longas(self):
        antigo = dict(seminario.PRAZOS)
        try:
            seminario.PRAZOS["sessao"] = time.monotonic() + 1.0
            seminario.PRAZOS["turno"] = time.monotonic() + 50
            self.assertLessEqual(seminario.limitar_timeout(120), 1.0)
            seminario.PRAZOS["turno"] = time.monotonic() + 0.5
            self.assertLessEqual(seminario.limitar_timeout(120), 0.5)
            script = os.path.join(self.tmp, "lento.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write("import time\ntime.sleep(30)\nprint('fim')\n")
            part = {"comando": [sys.executable, script], "prompt_via": "stdin", "formato_saida": "texto"}
            inicio = time.monotonic()
            res = seminario.executar_cli(part, "oi", 60, self.tmp)
            self.assertLess(time.monotonic() - inicio, 10)
            self.assertIn("tempo esgotado", res.erro)
            cam = self.camara()
            os.makedirs(cam)
            inicio = time.monotonic()
            seminario.PRAZOS["sessao"] = time.monotonic() + 1.0
            seminario.PRAZOS["turno"] = None
            r = seminario.executar_ferramenta("executar_comando", {"comando": "sleep 30"}, cam, {}, mock=False)
            self.assertLess(time.monotonic() - inicio, 10)
            self.assertIn("tempo esgotado", r)
            seminario.PRAZOS["sessao"] = time.monotonic() - 1
            r = seminario.executar_ferramenta("executar_comando", {"comando": "echo oi"}, cam, {}, mock=False)
            self.assertIn("prazo", r)
            r = seminario._http_get("https://example.com/", 30)
            self.assertIn("prazo", r)
            status, _, erro = seminario._http_post("https://example.com/", b"{}", "x", 30)
            self.assertIsNone(status)
            self.assertIn("prazo", erro)
        finally:
            seminario.PRAZOS.update(antigo)

    # 11. conversa completa com etapas intermediárias
    def test_r11_conversa_inclui_etapas_intermediarias_do_deepseek(self):
        cam = self.camara()
        p = rodar(["--mock", "--camara", cam, "--max-turnos", "6", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[-1]
        regs = registros(s)
        conversa = ler(os.path.join(s, "conversa-completa.md"))
        turnos = [r for r in regs if r["tipo"] == "turno"]
        self.assertTrue(turnos)
        for t in turnos:
            self.assertIn("### Fala %d " % t["fala"], conversa)
            self.assertIn(t["texto"], conversa)
        etapas = [r for r in regs if r["tipo"] == "deepseek_etapa"]
        self.assertTrue(etapas)
        intermediarias = []
        for et in etapas:
            try:
                msg = et["resposta_bruta"]["corpo"]["choices"][0]["message"]
            except Exception:
                continue
            if msg.get("tool_calls"):
                intermediarias.append((et, msg))
        self.assertTrue(intermediarias)
        for et, msg in intermediarias:
            self.assertIn("#### Etapa %s do turno do DeepSeek (chamada %s)" % (et["etapa"], et["chamada"]), conversa)
            if msg.get("content"):
                self.assertIn(msg["content"], conversa)
            for tc in msg["tool_calls"]:
                self.assertIn("Pediu a ferramenta %s" % tc["function"]["name"], conversa)
        for f in [r for r in regs if r["tipo"] == "ferramenta"]:
            self.assertIn("#### Ferramenta usada por", conversa)


import time


class TestReauditoria(Base):
    def orc(self):
        pasta = tempfile.mkdtemp(dir=self.tmp)
        reg = seminario.Registro(pasta)
        reg.acrescentar({"tipo": "inicio", "modo": "teste unitário"})
        return reg, seminario.Orcamento(reg, "0.05", 0.3, 1.2, 1500)

    def debate(self, extra=()):
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida] + list(extra))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return sessoes(self.saida)[-1]

    def test_liquidacao_duplicada_congela_conta(self):
        reg, orc = self.orc()
        _, reserva, _, _ = orc.reservar("ds-001", b"{}", "teste")
        orc.liquidar("ds-001", reserva, {"prompt_tokens": 10, "completion_tokens": 2}, "ok")
        with self.assertRaises(seminario.ContaCongelada):
            orc.liquidar("ds-001", reserva, None, "repetida")
        regs = reg.ler()
        self.assertEqual(len([r for r in regs if r["tipo"] == "orcamento_liquidacao"]), 1)
        dup = [r for r in regs if r["tipo"] == "orcamento_liquidacao_duplicada"]
        self.assertEqual(len(dup), 1)
        self.assertTrue(dup[0]["conta_congelada"])
        # Uma nova instância também continua congelada.
        outro = seminario.Orcamento(seminario.Registro(reg.pasta), "0.05", 0.3, 1.2, 1500)
        with self.assertRaises(seminario.ContaCongelada):
            outro.reservar("ds-002", b"{}", "teste")
        with self.assertRaises(seminario.ContaCongelada):
            outro.liquidar("ds-002", reserva, None, "depois do congelamento")

    def test_liquidacao_duplicada_para_sessao(self):
        original = seminario.Orcamento.liquidar

        def duplicar(self_, chamada, reserva, uso, motivo):
            custo = original(self_, chamada, reserva, uso, motivo)
            original(self_, chamada, reserva, uso, motivo)
            return custo

        with mock.patch.object(seminario.Orcamento, "liquidar", duplicar), \
             contextlib.redirect_stdout(io.StringIO()) as saida:
            rc = seminario.main(["--mock", "--modo", "debate", "--rodadas", "3", "--saida", self.saida])
        self.assertEqual(rc, 2, saida.getvalue())
        regs = registros(sessoes(self.saida)[-1])
        self.assertEqual(regs[-1]["tipo"], "orcamento_liquidacao_duplicada")
        self.assertFalse([r for r in regs if r["tipo"] == "fim"])
        self.assertEqual(len([r for r in regs if r["tipo"] == "orcamento_reserva"]), 1)

    def test_registro_vazio_ou_sem_evento_inicial_falha_sem_testemunha(self):
        vazio = tempfile.mkdtemp(dir=self.tmp)
        self.assertFalse(seminario.Registro(vazio).verificar()[0])
        self.assertEqual(rodar(["verificar-registro", "--registro", vazio]).returncode, 3)
        with self.assertRaises(seminario.ErroSeminario):
            seminario.Registro(vazio).acrescentar({"tipo": "turno"})

        cfg = self.config_alterada(lambda c: c.update({"mcp_servers": [
            {"nome": "falso", "comando": ["{python}", "nao-executar.py"], "ferramentas_simuladas": ["consultar"]}]}))
        img = os.path.join(self.tmp, "a.png")
        criar_png(img)
        p = rodar(["--mock", "--modo", "camara", "--camara", self.camara(), "--max-turnos", "1",
                   "--saida", self.saida, "--config", cfg, "--imagens", img])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        s = sessoes(self.saida)[-1]
        regs = registros(s)
        self.assertEqual(regs[0]["tipo"], "inicio")
        self.assertEqual(regs[0]["sessao_id"], os.path.basename(s))
        self.assertEqual(regs[0]["hash_genese"], seminario.GENESE)
        self.assertEqual(regs[0]["hash_anterior"], seminario.GENESE)
        self.assertTrue([r for r in regs[1:] if r["tipo"] == "imagem_anexada"])
        self.assertTrue([r for r in regs[1:] if r["tipo"] == "mcp_ignorado"])

        led = os.path.join(s, "sessao.jsonl")
        cab = os.path.join(s, "sessao.cabeca.json")
        # Reconstrói uma cadeia coerente sem o evento inicial.
        anterior = seminario.GENESE
        novos = []
        for i, r in enumerate(regs[1:], start=1):
            n = {k: v for k, v in r.items() if k != "hash"}
            n["seq"] = i
            n["hash_anterior"] = anterior
            n["hash"] = seminario.sha256_texto(seminario.canonico(n))
            anterior = n["hash"]
            novos.append(n)
        with open(led, "w", encoding="utf-8") as f:
            for n in novos:
                f.write(json.dumps(n, ensure_ascii=False) + "\n")
        with open(cab, "w", encoding="utf-8") as f:
            json.dump({"registros": len(novos), "ultimo_hash": anterior}, f)
        ok, _, motivo = seminario.Registro(s).verificar()
        self.assertFalse(ok)
        self.assertIn("inicio", motivo)

        # Sessão trocada: evento inicial com identificador de outra sessão.
        n = {k: v for k, v in regs[0].items() if k != "hash"}
        n["sessao_id"] = "outra-sessao"
        n["hash"] = seminario.sha256_texto(seminario.canonico(n))
        with open(led, "w", encoding="utf-8") as f:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
        with open(cab, "w", encoding="utf-8") as f:
            json.dump({"registros": 1, "ultimo_hash": n["hash"]}, f)
        self.assertFalse(seminario.Registro(s).verificar()[0])

        # Apagar o registro e a cabeça não torna o registro válido.
        os.remove(led)
        os.remove(cab)
        self.assertFalse(seminario.Registro(s).verificar()[0])
        self.assertEqual(rodar(["verificar-registro", "--registro", s]).returncode, 3)

    def test_ao_vivo_sem_testemunha_exige_opcao_explicita(self):
        args = ["--modo", "debate", "--rodadas", "1", "--saida", self.saida]
        with mock.patch.object(seminario, "executar_sessao", return_value=0) as executar, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(seminario.main(args), 2)
            executar.assert_not_called()
        self.assertIn("AVISO", out.getvalue())
        self.assertIn("--sem-testemunha", out.getvalue())
        self.assertFalse(os.path.exists(self.saida))

        with mock.patch.object(seminario, "executar_sessao", return_value=0) as executar, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(seminario.main(args + ["--sem-testemunha"]), 0)
            executar.assert_called_once()
        self.assertIn("AVISO", out.getvalue())

        t = os.path.join(self.tmp, "testemunha-{sessao}.json")
        with mock.patch.object(seminario, "executar_sessao", return_value=0) as executar, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(seminario.main(args + ["--testemunha", t]), 0)
            executar.assert_called_once()
        self.assertNotIn("AVISO", out.getvalue())
        with mock.patch.object(seminario, "executar_sessao", return_value=0), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(seminario.main(args + ["--testemunha", t, "--sem-testemunha"]), 2)

    def test_revogacao_so_confirma_custo_zero_com_401(self):
        cfg = seminario.carregar_config(CONFIG)
        casos = [
            (401, "", None, "verificacao_revogacao"),
            (200, "{}", None, "revogacao_nao_comprovada"),
            (403, "", None, "revogacao_nao_comprovada"),
            (500, "", None, "revogacao_nao_comprovada"),
            (None, "", "TimeoutError: simulado", "revogacao_nao_comprovada"),
        ]
        s = self.debate()
        for status, texto, erro, tipo in casos:
            with self.subTest(status=status):
                with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": CHAVE_FALSA}), \
                     mock.patch.object(seminario, "_http_post", return_value=(status, texto, erro)), \
                     contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = seminario.verificar_revogada(cfg, s, False, 401)
                ev = registros(s)[-1]
                self.assertEqual(ev["tipo"], tipo)
                if status == 401:
                    self.assertEqual(rc, 0)
                    self.assertEqual(ev["custo_usd"], 0)
                    self.assertIs(ev["revogada"], True)
                else:
                    self.assertEqual(rc, 2)
                    self.assertIs(ev["revogada"], False)
                    self.assertNotIn("custo_zero", ev)
                    self.assertEqual(ev["custo_usd"], "desconhecido")
                if status == 200:
                    self.assertEqual(ev["nivel"], "ALERTA")
                    self.assertTrue(ev["chave_ativa"])
                    self.assertEqual(ev["uso"], "desconhecido")
                    self.assertIn("ALERTA", out.getvalue())
        self.assertTrue(seminario.Registro(s).verificar()[0])

    def dns(self, ip):
        return [(seminario.socket.AF_INET, seminario.socket.SOCK_STREAM, 6, "", (ip, 443))]

    def test_post_recusa_endpoints_diferentes(self):
        invalidos = [
            "http://api.deepseek.com/chat/completions",
            "https://api.deepseek.com:8443/chat/completions",
            "https://api.deepseek.com.evil.example/chat/completions",
            "https://evil.example/chat/completions",
            "https://usuario@api.deepseek.com/chat/completions",
            "https://127.0.0.1/chat/completions",
            "https://api.deepseek.com:0/chat/completions",
            "https://api.deepseek.com\\@evil.example/",
            "", None,
        ]
        with mock.patch.object(seminario, "_enviar_post_fixado") as enviar:
            for url in invalidos:
                status, _, erro = seminario._http_post(url, b"{}", CHAVE_FALSA, 5)
                self.assertIsNone(status, url)
                self.assertIn("RECUSADO", erro, url)
            enviar.assert_not_called()

        cfg = self.config_alterada(lambda c: c["deepseek"].update({"url": "https://evil.example/chat/completions"}))
        p = rodar(["--mock", "--modo", "debate", "--rodadas", "1", "--saida", self.saida, "--config", cfg])
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("api.deepseek.com", p.stdout)
        self.assertFalse(os.path.exists(self.saida))
        self.assertEqual(seminario.validar_url_deepseek("https://api.deepseek.com:443/chat/completions"),
                         "https://api.deepseek.com:443/chat/completions")

    def test_post_bloqueia_ssrf_e_redirecionamentos(self):
        url = seminario.DEEPSEEK_URL
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.169.254"):
            with mock.patch.object(seminario.socket, "getaddrinfo", return_value=self.dns(ip)), \
                 mock.patch.object(seminario, "_enviar_post_fixado") as enviar:
                status, _, erro = seminario._http_post(url, b"{}", CHAVE_FALSA, 5)
                self.assertIsNone(status)
                self.assertIn("RECUSADO", erro)
                enviar.assert_not_called()

        with mock.patch.object(seminario.socket, "getaddrinfo", return_value=self.dns("8.8.8.8")):
            for destino in ("http://169.254.169.254/", "https://evil.example/x", "file:///etc/passwd"):
                with mock.patch.object(seminario, "_enviar_post_fixado", return_value=(307, destino, "")) as enviar:
                    status, _, erro = seminario._http_post(url, b"{}", CHAVE_FALSA, 5)
                    self.assertIsNone(status)
                    self.assertIn("RECUSADO", erro)
                    self.assertEqual(enviar.call_count, 1)
            with mock.patch.object(seminario, "_enviar_post_fixado", return_value=(307, "/chat/completions", "")) as enviar:
                status, _, erro = seminario._http_post(url, b"{}", CHAVE_FALSA, 5)
                self.assertIsNone(status)
                self.assertIn("redirecionamentos", erro)
                self.assertEqual(enviar.call_count, 1)
            with mock.patch.object(seminario, "_enviar_post_fixado", return_value=(401, None, "nao")) as enviar:
                self.assertEqual(seminario._http_post(url, b"{}", CHAVE_FALSA, 5), (401, "nao", None))

        # O segundo salto também é resolvido e validado.
        with mock.patch.object(seminario.socket, "getaddrinfo",
                               side_effect=[self.dns("8.8.8.8"), self.dns("127.0.0.1")]), \
             mock.patch.object(seminario, "_enviar_post_fixado", return_value=(308, "/chat/completions", "")) as enviar:
            status, _, erro = seminario._http_post(url, b"{}", CHAVE_FALSA, 5)
            self.assertIsNone(status)
            self.assertIn("RECUSADO", erro)
            self.assertEqual(enviar.call_count, 1)

    def test_post_conecta_ao_ip_validado_sem_proxy(self):
        sock = mock.MagicMock()
        conexao = mock.MagicMock()
        resp = conexao.getresponse.return_value
        resp.status = 200
        resp.getheader.return_value = None
        resp.read.return_value = b'{"ok": true}'
        ctx = conexao._context
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}), \
             mock.patch.object(seminario.socket, "getaddrinfo", return_value=self.dns("8.8.8.8")), \
             mock.patch.object(seminario.socket, "create_connection", return_value=sock) as criar, \
             mock.patch.object(seminario.http.client, "HTTPSConnection", return_value=conexao), \
             mock.patch.object(seminario.urllib.request, "urlopen", side_effect=AssertionError("urlopen não deve ser usado")):
            res = seminario._http_post(seminario.DEEPSEEK_URL, b"{}", CHAVE_FALSA, 5)
        self.assertEqual(res, (200, '{"ok": true}', None))
        self.assertEqual(criar.call_args[0][0], ("8.8.8.8", 443))
        self.assertEqual(ctx.wrap_socket.call_args[1]["server_hostname"], "api.deepseek.com")
        self.assertEqual(conexao.request.call_args[0][:2], ("POST", "/chat/completions"))


class TestReauditoria5884e34(Base):
    def orc(self):
        pasta = tempfile.mkdtemp(dir=self.tmp)
        reg = seminario.Registro(pasta)
        reg.acrescentar({"tipo": "inicio", "modo": "teste unitário"})
        return reg, seminario.Orcamento(reg, "0.05", 0.3, 1.2, 1500)

    def test_custo_acima_da_reserva_congela_e_registra_custo(self):
        reg, orc = self.orc()
        _, reserva, _, _ = orc.reservar("ds-001", b"{}", "teste")
        with self.assertRaises(seminario.ContaCongelada):
            orc.liquidar("ds-001", reserva, {"prompt_tokens": 100, "completion_tokens": 2000}, "excesso")
        regs = reg.ler()
        liquidacoes = [r for r in regs if r["tipo"] == "orcamento_liquidacao"]
        self.assertEqual(len(liquidacoes), 1)
        self.assertTrue(liquidacoes[0]["conta_congelada"])
        self.assertGreater(Decimal(liquidacoes[0]["custo_usd"]), reserva)
        outro = seminario.Orcamento(seminario.Registro(reg.pasta), "0.05", 0.3, 1.2, 1500)
        with self.assertRaises(seminario.ContaCongelada):
            outro.reservar("ds-002", b"{}", "teste")

    def test_custo_dentro_da_reserva_nao_congela(self):
        reg, orc = self.orc()
        _, reserva, _, _ = orc.reservar("ds-001", b"{}", "teste")
        orc.liquidar("ds-001", reserva, {"prompt_tokens": 10, "completion_tokens": 2}, "ok")
        ok, _, _, _ = orc.reservar("ds-002", b"{}", "teste")
        self.assertTrue(ok)

    def test_excesso_interrompe_debate_e_camara(self):
        for modo in ("debate", "camara"):
            with self.subTest(modo=modo):
                original = seminario.Orcamento.liquidar

                def exceder(self_, chamada, reserva, uso, motivo):
                    return original(self_, chamada, reserva,
                                    {"prompt_tokens": 0, "completion_tokens": 100000}, motivo)

                saida = os.path.join(self.tmp, "saida-" + modo)
                args = ["--mock", "--modo", modo, "--rodadas", "3", "--saida", saida]
                if modo == "camara":
                    args += ["--camara", self.camara("camara-" + modo), "--max-turnos", "3"]
                with mock.patch.object(seminario.Orcamento, "liquidar", exceder), \
                     contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = seminario.main(args)
                self.assertEqual(rc, 2, out.getvalue())
                regs = registros(sessoes(saida)[-1])
                self.assertEqual(len([r for r in regs if r["tipo"] == "orcamento_reserva"]), 1)
                self.assertTrue(any(r.get("conta_congelada") for r in regs))
                self.assertFalse([r for r in regs if r["tipo"] == "fim"])

    def test_post_recusa_todos_os_redirecionamentos(self):
        dns = [(seminario.socket.AF_INET, seminario.socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]
        with mock.patch.object(seminario.socket, "getaddrinfo", return_value=dns):
            for codigo in (300, 301, 302, 303, 304, 307, 308):
                for destino in ("/chat/completions", "https://api.deepseek.com/chat/completions", None):
                    with self.subTest(codigo=codigo, destino=destino):
                        with mock.patch.object(seminario, "_enviar_post_fixado",
                                               return_value=(codigo, destino, "")) as enviar:
                            status, _, erro = seminario._http_post(seminario.DEEPSEEK_URL, b"{}", CHAVE_FALSA, 5)
                            self.assertIsNone(status)
                            self.assertIn("RECUSADO", erro)
                            self.assertEqual(enviar.call_count, 1)

    def test_testemunha_recusa_eventos_nao_confirmados(self):
        pasta = tempfile.mkdtemp(dir=self.tmp)
        teste = os.path.join(self.tmp, "testemunha.json")
        reg = seminario.Registro(pasta, testemunha=teste)
        reg.acrescentar({"tipo": "inicio"})
        primeiro = ler(teste)
        reg.acrescentar({"tipo": "turno"})
        self.assertTrue(reg.verificar()[0])
        with open(teste, "w", encoding="utf-8") as f:
            f.write(primeiro)
        ok, _, motivo = reg.verificar()
        self.assertFalse(ok)
        self.assertIn("não confirmados", motivo)
        self.assertEqual(rodar(["verificar-registro", "--registro", pasta, "--testemunha", teste]).returncode, 3)
        with self.assertRaises(seminario.ErroSeminario):
            reg.acrescentar({"tipo": "fim"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
