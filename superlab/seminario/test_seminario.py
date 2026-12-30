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
        p = rodar(["verify-revoked", "--mock", "--saida", self.saida])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = rodar(["verify-revoked", "--mock", "--mock-status", "200", "--saida", self.saida])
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
                                "ferramentas_bloqueadas": ["bloqueada"]}]
        p, regs, conversa = self.sessao(["--camara", self.camara(), "--max-turnos", "3"],
                                        cfg=self.config_alterada(alterar))
        ini = [r for r in regs if r["tipo"] == "mcp_iniciado"]
        self.assertEqual(len(ini), 1)
        self.assertEqual([f["ferramenta"] for f in ini[0]["ferramentas"]], ["consultar"])
        chamadas = [r for r in regs if r["tipo"] == "mcp_chamada"]
        self.assertTrue(chamadas)
        self.assertIn("resposta MCP", chamadas[0]["resultado"])
        self.assertIn("resposta MCP", conversa)
        fim = [r for r in regs if r["tipo"] == "mcp_encerrado"]
        self.assertEqual(len(fim), 1)
        self.assertEqual(fim[0]["codigo_saida"], 0)
        linhas = [json.loads(x) for x in ler(log).splitlines()]
        self.assertEqual(os.path.realpath(linhas[0]["cwd"]), os.path.realpath(self.camara()))
        self.assertFalse(linhas[0]["tem_deepseek"])
        self.assertIn("fim", linhas[-1])

    def test_mcp_debate_e_encerramento_em_erro(self):
        sem = self.novo()
        servidor = os.path.join(self.tmp, "servidor_mcp.py")
        with open(servidor, "w", encoding="utf-8") as f:
            f.write(SERVIDOR_MCP_FALSO)
        sem.cfg["mcp_servers"] = [{"nome": "falso", "comando": ["{python}", servidor], "iniciar_no_mock": True}]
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
        self.assertIsNotNone(sem.mcp[0].proc.poll())
        self.assertEqual(len([r for r in sem.registro.ler() if r["tipo"] == "mcp_chamada"]), 2)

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
        self.assertTrue([r for r in regs if r["tipo"] == "mcp_falhou"])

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




if __name__ == "__main__":
    unittest.main(verbosity=2)
