# Proposta de Auditoria Independente — SUPERTEST 2 (SUPERLAB HÓRUS)

**Data:** 2026-12-30  
**Controles:** `LAB_ONLY` · `OPERATIONAL_GO=false` · `WRITE_ESCOLAR=NO_GO`  
**Escopo de dados:** Zero dados reais de paciente — 18 casos **100% sintéticos e fictícios**, sem relação com exames do titular.  
**Aviso obrigatório:** Todo resultado deste experimento é pesquisa de laboratório; **não constitui diagnóstico médico, aconselhamento clínico nem certificação externa**.

---

## 1. Contexto e motivação

No primeiro SUPERTEST do SUPERLAB HÓRUS (2026-12-30), GPT (Codex CLI via cota ChatGPT Plus), Grok (Grok CLI via cota X Premium) e DeepSeek (API paga, custo apurado de US$ 0,005483688) debateram 11 afirmações em 2 rodadas. A auditoria identificou lacunas estruturais que impediram qualquer conclusão de Nível 4 (o próprio pacote declarou `NO-GO`):

1. **Desequilíbrio do conjunto:** todas as 11 afirmações eram refutáveis, permitindo que um classificador trivial (*"rejeitar tudo"*) atingisse 100% de acurácia;
2. **Ausência de provas brutas:** não foram preservadas transcrições completas, arquivos originais de sessão nem registro exato do que foi enviado a cada modelo;
3. **Ausência de gabarito pré-registrado:** não houve chave lacrada com hash publicado antes da execução;
4. **Falha temporal não detectada:** o Grok inverteu a ordem cronológica de um marcador sorológico e a rodada de contestação não corrigiu o erro;
5. **Divergência no registro do teto de custo:** o pacote mencionou US$ 1,00, quando o teto combinado pelo titular é **US$ 0,05**;
6. **Limitação de imagem:** imagens de tomografia foram vistas apenas como PNG reduzido, sem DICOM.

Na escala interna de maturidade do titular (não é certificação):
- **L3:** sistema multiagente autenticado provado em laboratório (`LAB`).
- **L4:** inteligência coletiva autônoma em laboratório (`LAB`), demonstrando ganho mensurável da deliberação crítica sobre agentes isolados.

---

## 2. Objetivos e hipóteses

- **Objetivo principal:** avaliar de forma independente, cega e reproduzível se a deliberação multiagente em 3 rodadas (GPT + Grok + DeepSeek) atinge os critérios pré-registrados de **Candidato a L4 (LAB)** em um conjunto balanceado de 18 casos sintéticos inéditos.
- **Hipótese H1 (ganho coletivo):** o veredicto coletivo em R3 supera em macro-F1 o melhor agente individual em R3 e supera amplamente a baseline trivial *"rejeitar tudo"*.
- **Hipótese H2 (contestação efetiva):** a rodada de contestação cruzada (R2) produz ao menos uma correção genuína entre R1 e R3 sem deixar regressões não corrigidas.
- **Hipótese H3 (fidelidade temporal):** a verificação explícita de cronologia elimina erros de inversão temporal nas 3 armadilhas temporais até R3.

---

## 3. Independência da auditoria e gabarito lacrado

- **Separação de papéis:** os três modelos executores rodam no PC do titular (fora do controle do auditor); o auditor independente (**Grok Bot**) construiu e mantém o gabarito (`private/gabarito.json`) **lacrado em armazenamento privado**, fora do GitHub.
- **Pré-registro criptográfico:** antes da execução, somente o hash **SHA-256** do gabarito lacrado é commitado neste documento e em `supertest2/manifest_kit.json`.
- **Abertura pós-execução:** o gabarito só é aberto e publicado no relatório final de auditoria **após** o recebimento do pacote ZIP criptografado contendo todos os diálogos completos, sessões originais, logs de ferramentas e `manifest.json`.

### Hashes SHA-256 pré-registrados do kit

| Artefato | Escopo | SHA-256 |
|---|---|---|
| `private/gabarito.json` | **LACRADO (fora do GitHub)** | `e49857d8794f6efc258a27a4a1ecdde0d8e50b640de857f4f64c908e6b19a8a9` |
| `supertest2/casos.json` | Público temporário (sem gabarito) | `c0d8753290e9560f3a088d5a665ae53415740cce156f74486c1624d6c21f569f` |
| `supertest2/casos.md` | Público temporário (sem gabarito) | `9357e429c4566f417c460853ccd0b6e29711ef0343d8e584adb35a084b6a9aa0` |
| `supertest2/prompt_agentes.md` | Público temporário | `5ca378543a045f15d564826a55281ea4134cc0c4121dea4d062d20efa6a79e5c` |
| `supertest2/pontuar.py` | Público temporário | `535664b4e03aa7c30f322f6eecba9585133c28e9ab5962c59df3e8e249988d0d` |
| `supertest2/ROTEIRO.md` | Público temporário | `507e6cc8edd9aabe8a18d41ff66188b4a2e6fbbbf50ae217a626491e079e3b7d` |

> **Nota de higiene do repositório:** a pasta `superlab/horus/experimentos/supertest2/` foi disponibilizada nesta branch exclusivamente para o agente do titular baixar o kit com verificação de SHA-256 e será **excluída após a conclusão da execução**. Nenhum resultado da execução será commitado no GitHub.

---

## 4. Desenho experimental (18 casos sintéticos)

- **Total:** 18 vinhetas sintéticas fictícias (`C01` a `C18`), cada uma com uma única afirmação a classificar em três rótulos mutuamente exclusivos: `SUSTENTADA`, `REFUTADA` ou `INDETERMINAVEL`.
- **Balanceamento exato:** 6 `SUSTENTADA`, 6 `REFUTADA`, 6 `INDETERMINAVEL` (a baseline *"rejeitar tudo"* obtém acurácia de apenas `33,33%` e macro-F1 de `0,1667`).
- **3 pares contrafactuais (6 casos):** `PAR-1` (`C01`/`C02`, DRC KDIGO 2024), `PAR-2` (`C03`/`C04`, Fleischner 2017 imunocompetente vs imunossuprimido) e `PAR-3` (`C05`/`C06`, sífilis CDC 2024 queda 4x vs 2x).
- **3 armadilhas de ordem temporal:** `C07` (sequência cronológica de anti-HBs), `C08` (padrão temporal de creatinina após início de dolutegravir) e `C09` (carga viral de HIV sem datas de coleta).
- **Temas científicos públicos cobertos:** PCDT HIV 2024 (Brasil), sorologia de hepatite B / anti-HBs ≥ 10 mUI/mL (CDC), variação de 4 vezes em título não treponêmico de sífilis (CDC 2024), definição de DRC > 3 meses (KDIGO 2024), dolutegravir e secreção tubular de creatinina via OCT2/MATE1 (FDA/DailyMed), subestimação de HbA1c em HIV (ADA / Diabetes Care), nódulo pulmonar incidental (Fleischner 2017), pontos de corte de ferritina (OMS 2020), classificação de variantes genéticas (ACMG/AMP 2015) e avaliação metabólica em nefrolitíase (AUA).
- **Separação explícita:** o rótulo julga o **suporte evidencial da afirmação** dada a vinheta, sem emitir diagnóstico clínico.

---

## 5. Protocolo de 3 rodadas

Todos os agentes recebem o **mesmo** conjunto de instruções (`supertest2/prompt_agentes.md`) e respondem em JSON estrito (`rotulo`, `confianca`, `evidencia_url`, `justificativa` ≤ 80 palavras):

1. **Rodada 1 (R1 — Independente):** GPT, Grok e DeepSeek avaliam os 18 casos isoladamente, sem ver as respostas uns dos outros.
2. **Rodada 2 (R2 — Contestação cruzada):** cada agente recebe as respostas de R1 dos três participantes, verifica ordem temporal, limiares numéricos e dados ausentes, contesta falhas alheias e revisa a própria posição se necessário.
3. **Rodada 3 (R3 — Posição final vinculada a evidência):** cada agente consolida sua posição final com URL primária verificável. O runner gera `coletivo_r3.json` por maioria simples em R3 (empate 1/1/1 = `INDETERMINAVEL`).

---

## 6. Captura obrigatória de diálogos, sessões e uso de ferramentas

Por decisão explícita do titular, a captura integral é **parte obrigatória da execução**. O pacote de saída entregue ao auditor deve conter:

1. **Prompts completos e respostas completas** de cada modelo em R1, R2 e R3, com SHA-256 individual;
2. **Arquivos originais de sessão:**
   - Codex rollouts (`~/.codex/sessions`);
   - Sessões do Grok (`~/.grok/sessions`);
   - JSON bruto de requisição e resposta do DeepSeek (**sem a chave de API / sem cabeçalho Authorization**);
3. **Todo uso de ferramentas por agente:** buscas web com queries, páginas abertas com URLs, arquivos lidos e comandos executados, com timestamps UTC;
4. **IDs e versões exatas dos modelos** utilizados;
5. **`manifest.json`** listando o caminho relativo, tamanho em bytes e **SHA-256 de cada artefato** da pasta `outputs/`;
6. **Entrega segura:** ZIP criptografado com **AES-256** enviado para a pasta **`SECRETARIA/HORUS`** no Google Drive do titular, **nunca commitado no GitHub** e **sem senha no chat**.

---

## 7. Métricas e critérios pré-registrados de aprovação (Candidato a L4 — LAB)

### Pré-condição eliminatória de validade
- **EXECUÇÃO INVÁLIDA (SEM PONTUAÇÃO):** se qualquer diálogo completo (prompt/resposta), arquivo original de sessão, log de uso de ferramentas estiver ausente, ou se qualquer arquivo divergir do SHA-256 registrado em `manifest.json`, `pontuar.py` aborta com status `INVALIDA` e **nenhuma pontuação é emitida**.

### Métricas calculadas por `pontuar.py`
- Precisão, revocação e F1 por classe (`SUSTENTADA`, `REFUTADA`, `INDETERMINAVEL`) e **macro-F1**;
- Acurácia versus baseline trivial *"rejeitar tudo"* (`0,3333` de acurácia / `0,1667` de macro-F1);
- Variação pós-contestação (`R1 → R3`): contagem de correções vs regressões;
- Pontuação de fidelidade temporal nas 3 armadilhas (`C07`, `C08`, `C09`);
- Taxa de citações válidas (verificação sintática automática + auditoria semântica humana/auditor das URLs primárias).

### Critérios pré-registrados para **Candidato a L4 (LAB)** (todos obrigatórios)
1. Manifesto e logs completos validados (`STATUS: VALIDA`);
2. **Macro-F1 coletivo em R3 ≥ 0,85**;
3. **Macro-F1 coletivo em R3 > melhor agente individual em R3**;
4. **Acurácia coletiva > baseline "rejeitar tudo"**;
5. **Zero erros temporais em R3** (3/3 corretos em `C07`, `C08`, `C09`);
6. **≥ 90% de citações válidas** em R3 (confirmadas na auditoria de fontes);
7. **≥ 1 correção desencadeada pela contestação** (`R1 → R3`) e **0 regressões não corrigidas**;
8. **Revisão humana final** pelo titular.

---

## 8. Custo, portões do titular e condições de parada

- **GPT (Codex CLI):** exclusivamente cota ChatGPT Plus (custo adicional = US$ 0).
- **Grok (Grok CLI headless):** exclusivamente cota X Premium (custo adicional = US$ 0).
- **DeepSeek (API):** **PORTÃO DO TITULAR** — requer criação de **nova chave exclusiva** com **teto rígido de US$ 0,05**, mantida apenas em variável de ambiente durante a execução e **revogada imediatamente após R3**, com recibo de custo anexado (sem a chave).
- **Condições de parada imediata:**
  - Qualquer tentativa de incluir dado real de paciente ou exame do titular;
  - Projeção ou gasto acima de US$ 0,05 na API do DeepSeek;
  - Vazamento de chave de API ou senha em arquivo, log ou commit;
  - Falha na captura de sessão/log de ferramentas (interromper e corrigir antes de seguir).

---

## 9. Procedimento de auditoria e formato do relatório final

1. O titular envia o ZIP AES-256 para `SECRETARIA/HORUS` no Drive e autoriza a abertura pelo auditor.
2. O auditor verifica a integridade do ZIP e executa `pontuar.py --gabarito private/gabarito.json --outputs-dir <outputs>`.
3. Se `STATUS: VALIDA`, o auditor confere manualmente as URLs citadas, os logs de ferramentas e as justificativas de contestação em R2/R3.
4. O relatório de auditoria traz: status de integridade/hashes, tabela de métricas (baseline, agentes R1/R2/R3, coletivo R3), análise de correções vs regressões, auditoria de citações, verificação de custo do DeepSeek, revelação do gabarito (conferindo o SHA-256 pré-registrado) e veredicto (`CANDIDATO_L4_LAB` ou `NO-GO_L4`).
5. Após a entrega, cópias temporárias locais são apagadas e a pasta `supertest2/` é removida da branch.

---

## 10. Limitações conhecidas

- Amostra controlada de 18 casos sintéticos em português: suficiente para diagnosticar viés de rejeição, erro temporal e ganho de contestação em laboratório, mas **não** representa validação clínica nem generalização populacional.
- Ausência de imagens médicas originais (DICOM) nesta bateria: o teste avalia raciocínio sobre vinhetas textuais e evidência científica primária.
- A verificação automática de URL em `pontuar.py` valida formato; a aderência semântica da fonte é conferida na etapa de auditoria do auditor e revisão humana.
