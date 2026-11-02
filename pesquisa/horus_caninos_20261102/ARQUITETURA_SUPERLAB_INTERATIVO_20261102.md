# HÓRUS ANUBS — SUPERLAB L4 interativo, arquitetura validada em Windows
Data: 2026-11-02 | somente literatura científica pública.

## Pedido do titular incorporado
- GPT + DeepSeek B fazem teste de consistência científica sobre hipóteses dentição/HIV.
- DeepSeek A tem missão exclusiva de investigar ruptura do padrão ancestral dos caninos, herança e persistência evolutiva.
- Agentes A e B devem interagir em turnos e responder objeções. DeepSeek C é revisor adversarial opcional.
- LIMITAÇÃO: sem integração GPT API neste workflow, a participação do GPT é uma síntese documental prévia produzida nesta conversa, com hash. Não é nova chamada viva ao GPT; depois de resultados pagos, o GPT poderá ler o artefato e emitir síntese final na conversa.
- Somente LAB, sem prontuário/genoma pessoal.

## Orquestração real no código: A1 -> B1 -> A2 -> B2 -> C3 (opcional)
1. A1 recebe perguntas e fontes DOI, sem resposta inicial do GPT.
2. B1 recebe o parecer já escrito pelo GPT, questiona a literatura e não recebe A1.
3. A2 recebe B1 e responde objeções, mantendo foco em evolução dentária.
4. B2 recebe A2 e B1; confronta com o parecer GPT e responde às objeções de A.
5. C3 recebe parecer GPT, A2 e B2 para revisão adversarial (opcional).
6. GPT reanalisa o artefato posteriormente nesta conversa. Não foi automatizado um novo turno da API OpenAI.

## Código e rastreabilidade
- Motor: pesquisa/horus_caninos_20261102/superlab_interactive_l4.py
- Testes novos: pesquisa/horus_caninos_20261102/test_superlab_interactive_l4.py (14 testes)
- Testes anteriores: supertest_l4.py (20), test_deepseek_dual_lab.py (9).
- Windows offline: .github/workflows/horus-l4-windows-offline-20261102.yml
- API paga: .github/workflows/horus-evodevo-deepseek-20261102.yml (somente despacho manual autorizado, branch main).
- DeepSeek deepseek-flash, saída JSON com validação, thinking disabled, máximo 1400 tokens de saída por chamada.
- 4 chamadas pagas (A1/B1/A2/B2) ou 5 com C3; sem tentativas automáticas. Estimativa pelo custo de pico máximo: entrada US$0,30/M, saída US$1,20/M. Teto local de estimativa US$0,50, que NÃO é bloqueio de cobrança do provedor.
- Check de saída sem dados pessoais, limite de bytes, hashes de pareceres e do GPT baseline.
- A API, sem ferramentas próprias de leitura dos artigos, não comprova leitura integral; DOI é ponto de referência para revisão.

## Teste real no runner Windows
- Execução: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41522921351
- Status: completed / SUCCESS.
- Runner: GENERAL-LAB-WINDOWS.
- 20 + 9 + 14 = 43 testes offline PASS.
- Dry-run A1,B1,A2,B2,C3: PASS; custo previsto US$0,01123; paid_calls=0.
- Fake API nos testes confirma troca de mensagens entre os agentes.
- Revisão real DeepSeek: NÃO EXECUTADA. Workflow pago disponível no branch LAB, ainda não na main; ferramenta GitHub desta sessão não fornece disparo manual.

## Decisão
GO somente LAB offline no Windows. Não homologar ciência, HIV nem causalidade fóssil; aguardar execução paga realmente registrada e revisão final GPT sobre a saída.
