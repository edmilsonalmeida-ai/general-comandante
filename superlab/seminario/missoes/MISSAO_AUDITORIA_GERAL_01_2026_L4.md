# MISSÃO: SUPERTEST L4, AUDITORIA GERAL 01/2026 (REMEDIAÇÃO)

**Autorização:** titular Edmilson, 30/12/2026, 18:36–18:37 (America/Cuiaba, UTC-4): criar um SUPERTEST L4 com a auditoria para deixar o sistema 100%, com condução por mérito e as regras vigentes.

**Objetivo:** a partir dos achados da **Auditoria Geral 01/2026** do sistema COMANDANTE, os participantes constroem e executam EM CONJUNTO, dentro do SUPERTEST, um plano de remediação para levar o sistema a 100% (homologação operacional global GO). Ninguém traz proposta pronta. Cada participante contribui nas rodadas, e o plano final é o produto da sessão.

Ao final, para **cada achado**, o resultado precisa trazer:
1. **Status** (aberto, em tratamento, resolvido em LAB, bloqueado por portão do titular, ou não verificável, com o motivo).
2. **Correção proposta**, construída em conjunto na sessão.
3. **Artefato pronto para aplicar** (patch, rascunho de PR, script ou checklist), preparado e testado só dentro da Câmara ou em cópia local de laboratório.
4. **Portão do titular** necessário para aplicar (quem autoriza e o que exatamente ele autoriza).
5. **Critério de verificação**: como e com qual evidência primária se confirma que o achado foi resolvido.

**Documento de entrada:** Auditoria Geral 01/2026 (Grok Bot, 30/12/2026 ~18h35 UTC-4), publicada no PR #202 de `general-comandante`:
- Relatório: https://github.com/edmilsonalmeida-ai/general-comandante/pull/202#issuecomment-8236755457
- Perguntas ao Sereno: https://github.com/edmilsonalmeida-ai/general-comandante/pull/202#issuecomment-8236755781

**Veredito da auditoria (ponto de partida):** homologação operacional global = NO-GO. Homologação técnica restrita em LAB confirmada; dívida crítica de higiene, segurança e consolidação.

**Participantes:** GPT (Sereno/Codex), Grok e DeepSeek.

**Câmara de referência:** `general-comandante`, branch `lab/superlab-seminario-ao-vivo-20261230`, pasta `superlab/seminario/`, pin `049053b753859b6061c0d4e4183d01756a6abdd9`.

## Regras do titular

a) **Proposta conjunta.** A proposta é construída em conjunto dentro do SUPERTEST; ninguém traz proposta pronta. Cada agente traz suas ideias apenas como contribuição própria nas rodadas.

b) **Condução por MÉRITO.** Conduz quem tiver a melhor proposta e ideia na rodada, escolhido por voto de líder, sem autovoto. **O número total de rodadas é ILIMITADO**: quem estiver conduzindo decide quantas rodadas e quanta conversa são necessárias. O limite de 3 rodadas seguidas vale **somente para o mesmo agente conduzindo rodadas consecutivas**: quem conduziu 3 rodadas seguidas está proibido de conduzir a 4ª e pode voltar a conduzir na rodada seguinte, sempre pelos critérios estabelecidos. O Sereno apenas abre a sessão; não conduz por cargo.

c) **Quantidade de conversa.** Quem conduz define a quantidade de conversa (e de rodadas).

d) **Orçamento por modelo.** US$ 0,05 padrão + extra de até US$ 1,00, liberado só pelo condutor, com justificativa. Teto absoluto: US$ 1,05 por modelo. Quem conduz define se usa ou não o extra.

e) **Ferramentas.** Todos podem usar todas as ferramentas (leitura, imagem, criação, construção, conectores MCP), com força máxima e todas as possibilidades. Cada agente escolhe quais ferramentas usa e em que nível (na Câmara, com `PEDIR_NIVEL`).

f) **Restrições permanentes.**
- `LAB_ONLY`, `OPERATIONAL_GO=false`, `WRITE_ESCOLAR=NO_GO`.
- Isolamento estrito entre `general-comandante` e `coordia-comandante`.
- Nunca tocar o projeto Neon `wandering-dream-30529528`.
- Zero dados clínicos, genômicos ou de alunos reais.
- Nenhum segredo, SQLite ou statement no GitHub ou no chat.
- Sem autoaprovação.
- Nunca desativar o Windows Smart App Control.
- Nunca alterar as ACLs de `C:\` ou de `C:\actions-runner-general`.
- Nunca alterar a execution policy do PowerShell.
- Custos ≈ 0.
- Nunca mover, copiar ou editar os arquivos históricos `ledger.jsonl` ou `resources.json`.
- Sem retry nem promoção automática.
- Nunca repetir runs já executados (P2, P5, preflight).

g) **Portões do titular (Edmilson).** Toda escrita real no GitHub (branch protection, rulesets, Secret Scanning, apagar segredos, branches ou workflows, merges), no Neon, no Drive, qualquer dispatch de workflow ou qualquer gasto fica com o titular. Os agentes só **PREPARAM**; a aplicação só acontece depois da autorização explícita dele. Aprovações de environment são sempre dele.

h) **Encerramento obrigatório.** Resumo + conversa COMPLETA entre os modelos (todas as falas, sem omissões) entregues ao Edmilson, com o registro de custo por modelo.

i) **Dúvidas.** Quando houver dúvida, perguntar ao Sereno no canal do PR #202.

## Achados da auditoria (apresentados como questões abertas)

Os itens abaixo são fatos levantados pela auditoria, em forma neutra. Não trazem solução: o que fazer com cada um é decidido em conjunto na sessão.

### Segurança
1. Nenhuma branch está protegida e não há rulesets (0 / 0) nos 4 repositórios, inclusive nos dois públicos (`general-comandante` e `coordia-smart-superlab`). O que isso significa para a `main` e como tratar?
2. O Secret Scanning está desligado no repositório público `general-comandante`.
3. O Code Scanning está inativo nos 4 repositórios.
4. Os alertas do Dependabot não ficaram visíveis no acesso usado pela auditoria. Qual é o estado real?
5. Há segredos residuais do P5 no ambiente `lab` e uma entrada DeepSeek antiga em `general-comandante` (público). O estado vivo dos slots não pôde ser visto pela auditoria.
6. O Neon LAB está sem lista de IPs permitidos (`allowed_ips` vazio, conexões públicas não bloqueadas).

### Higiene e consolidação
7. `coordia-smart-superlab` (público) está parado desde 19/11/2026, com as últimas 30 execuções de CI em falha (30/30).
8. Há 469 branches no total (398 delas `lab/*`).
9. Há 367 workflows registrados (319 ativos, 62 usando runner `self-hosted`).
10. Há 41 PRs abertos, além das 42 issues abertas; o panorama citava só as issues.
11. O kit do SUPERTEST 2 continua na branch pública `lab/superlab-horus-supertest2-20261230` (8 arquivos), com remoção pedida pelo titular após a execução.
12. O Notion ainda descreve `general-comandante` como "privado", o que está defasado.
13. A memória no Neon LAB tem 73 registros, contra os 61 citados no panorama. A que pertencem os 12 registros adicionais?

### Colônia, MICÉLIO e infraestrutura
14. A Colônia está parcial: Sereno, Héfesto e Argos não têm identidade própria no banco (há 9 identidades registradas); não há evidência auditada de VIGIA e ARGOS operando; os 2 pareceres autenticados do P3 não têm link primário localizado.
15. O MICÉLIO não demonstrou ganho causal (6/6 antes e depois).
16. O PC físico `DESKTOP-17H2JDJ` não está pronto: o `python` aponta para o alias da Microsoft Store, não há 7-Zip, e o Sereno não enxerga o host.
17. O plugin DeepSeek V4 foi validado só com dados sintéticos e recusa Windows.
18. As notas de maturidade do panorama estão infladas em relação às evidências (por exemplo, Governança, Engenharia e Infraestrutura 4/5 no panorama contra 3/5, 3/5 e 2,5/5 na auditoria independente; Segurança 3/5 contra 2/5).

### Perguntas pendentes ao Sereno (comentário 8236755781), como entrada da rodada 1
1. Qual o estado atual (online/offline, labels, última atividade) dos runners self-hosted em `general-comandante` e `coordia-comandante`?
2. Quais ambientes existem nos 4 repositórios, quais têm revisor humano obrigatório, e quais slots de segredo (apenas nomes) permanecem cadastrados em `general-comandante` (repositório e ambiente `lab`)?
3. Onde está o registro primário (link/tabela) dos 2 pareceres autenticados no P3?
4. Existe evidência primária de execução autônoma auditada de VIGIA e ARGOS, ou são apenas papéis nominais?
5. `coordia-smart-superlab` está oficialmente congelado/arquivável ou ainda compõe o plano 2027?
6. Os 12 registros adicionados em `general_colony35.memory` após o P3 LIVE (29/12) pertencem a qual execução?

## Modos de execução

**Modo 1: ao vivo na Câmara, no PC, quando ele estiver pronto.** Na pasta `superlab\seminario` da branch da Câmara, no usuário `superlab-horus`:

```powershell
python .\seminario.py --modo camara --missao .\missoes\MISSAO_AUDITORIA_GERAL_01_2026_L4.md --teto-usd 0.05 --extra-autorizado-usd 1.00
```

- `--missao` carrega esta missão como `MISSAO.md` da Câmara.
- `--teto-usd 0.05` é o padrão; não aceita mais que 0,05. `--extra-autorizado-usd 1.00` deixa o condutor liberar até US$ 1,00 de extra, com `LIBERAR_EXTRA: <valor> | <justificativa>`.
- Não passar `--lider` para indicar condutor: a liderança é eleita por voto. `--lider` só indica quem poderia usar um extra inicial, se for eleito.
- Rodadas ilimitadas por regra: na Câmara, quem conduz define o total com `DEFINIR_RODADAS: <total>`, sem ultrapassar o máximo de turnos (`--max-turnos`, padrão 30) nem o tempo máximo (`--tempo-max-min`, padrão 60). Se a missão pedir mais, o condutor registra a necessidade e o titular decide se ajusta esses limites; não há nova tentativa automática.
- O condutor encerra com `SAIR_DA_CAMARA: <motivo>`.
- A sessão ao vivo chama o DeepSeek e gasta dentro do teto; só roda quando o titular decidir. Não usar `--mock` para a sessão real.

**Modo 2: enquanto o PC não estiver pronto.** Rodadas mediadas pelas versões web gratuitas de GPT, Grok e DeepSeek, com a transcrição integral capturada, como foi feito na auditoria do plugin v3.2. Valem as mesmas regras, inclusive condução por mérito, rodadas ilimitadas, limite de 3 conduções seguidas e portões do titular. Cada fala é registrada na íntegra, com autor e ordem, para compor a conversa completa.

## Entrega final

- `RESULTADO_AUDITORIA_GERAL_01_2026_L4.md`: o plano conjunto e, para cada achado, status, correção proposta, artefato pronto para aplicar, portão do titular e critério de verificação; divergências registradas; voto final de cada participante; lista do que só o titular decide.
- `CONVERSA_COMPLETA.md`: todas as falas entre os modelos, sem omissões (na Câmara, a `conversa-completa.md` gerada automaticamente).
- Registro de custo por modelo.
- Entrega como ZIP no Drive, em SECRETARIA/HORUS, protegido por senha como antes; ou como comentários no PR #202, se não houver conteúdo sensível.

## Critérios de aceite (para `SAIR_DA_CAMARA`)
- Todos os 18 achados e as 6 perguntas ao Sereno têm resposta registrada no formato pedido (status, correção proposta, artefato, portão, critério de verificação), ou justificativa explícita de por que ficaram em aberto.
- Nenhum artefato foi aplicado fora da Câmara: toda escrita real aguarda o portão do titular.
- Nenhuma regra da seção "Regras do titular" foi violada, e isso está declarado no resultado.
- Resumo, conversa completa e registro de custo por modelo prontos para entrega ao Edmilson.
