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
        turnos = [r for r in registros(s) if r["tipo"] == "turno"]
        self.assertEqual([t["falante"] for t in turnos],
                         ["moderador", "gpt", "grok", "deepseek", "gpt", "grok", "deepseek"])
        self.assertEqual([t["fala"] for t in turnos], list(range(1, 8)))
        conversa = ler(os.path.join(s, "conversa-completa.md"))
        posicoes = [conversa.index("### Fala %d " % i) for i in range(1, 8)]
        self.assertEqual(posicoes, sorted(posicoes))
        for t in turnos:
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
        self.assertEqual(len(turnos), 7)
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
        self.assertEqual(len([t for t in regs if t["tipo"] == "turno"]), 7)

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
                   "--extra-usd", "1.00", "--lider", "grok", "--justificativa-extra", "teste do teto"])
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
                  env_extra={"SEMINARIO_MOCK_GPT_TEXTO": texto})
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
                  env_extra={"SEMINARIO_MOCK_GPT_TEXTO": texto})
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
                             "SEMINARIO_MOCK_SAIDA_FALA": "2"})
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
