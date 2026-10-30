# GENERAL — Plano completo do SuperLAB acadêmico

Protocolo: GENERAL-ACADEMICO-CE-20261030-001  
Data: 30/10/2026 — America/Campo_Grande  
Responsável pela decisão: Edmilson dos Santos Almeida  
Executor técnico: assistente nesta sessão e ferramentas autorizadas  
Destino: Câmara Extra, expediente próprio no repositório privado general-comandante  
Estado: IMPLEMENTAÇÃO PARCIAL; PLANO SUBMETIDO PARA PARECER, SEM HOMOLOGAÇÃO.

## 1. Objetivo e produto final

Implementar uma ferramenta acadêmica própria do GENERAL que receba projeto, edital e referências; preserve os originais; produza análises por critérios; confronte pareceres; exija evidências; e entregue relatório consolidado e proposta de alterações para decisão humana.

Primeiro caso real: pré-projeto de doutorado sobre terras indígenas e agronegócio em Confresa–Vila Rica, versão FINAL_SUBMISSAO de 26/09/2026. O uso inicial é pessoal e acadêmico. Comercialização, dados escolares e operação do CoorDIA estão fora desta missão.

O produto final inclui: comando executável; entrada de documentos; seleção do edital; revisores configurados; orçamento e limites; relatório com fontes e divergências; versão revisada em arquivo separado; instruções de uso; testes; registro verificável de execução e parecer independente.

## 2. Evidência disponível e limites

- PR GENERAL #7, rascunho, sem merge: https://github.com/edmilsonalmeida-ai/general-comandante/pull/7
- Base técnica examinada: commit 5f646b23730d30b639d7234e7470e766349e24db, branch lab/general-academic-pilot-20261030.
- Componentes existentes: academic_lab/audit.py, review.py, test_audit.py, test_review.py e recibos mínimos.
- 15 testes locais passaram. A execução real consolidou um parecer do assistente desta sessão, com seis critérios, nove achados e sete recomendações de revisão; as nove citações foram localizadas no texto extraído.
- O conferidor valida presença de texto, vínculos e condições específicas. Não prova a validade semântica das interpretações, a completude da revisão ou a originalidade científica.
- Não houve chamada a OpenAI/xAI, revisão por outro modelo, execução Windows ou homologação L4 acadêmica.
- A presença de OPENAI_API_KEY e XAI_API_KEY foi verificada apenas por booleanos neste ambiente: ambas ausentes. Isso não informa o estado dos segredos do GitHub ou do Windows.
- O componente rejeita origem declarada CoorDIA, caminhos externos, links simbólicos e sobrescrita dos arquivos de entrada. Não há comprovação de isolamento integral de contas, credenciais ou armazenamento.
- O manuscrito não foi alterado. O nome FINAL_SUBMISSAO identifica a versão localizada, não certifica submissão ou aprovação.

## 3. Separação obrigatória e significado de GENERAL

Há duas utilizações distintas da palavra GENERAL:

| Nome | Significado | Valor para esta missão |
| --- | --- | --- |
| Projeto GENERAL | Domínio pessoal e acadêmico em general-comandante | Único destino dos documentos e resultados desta missão |
| Runner GENERAL do CoorDIA | Nome operacional de GitHub-hosted ubuntu-24.04 em workflow do coordia-comandante | Evidência de infraestrutura sintética distinta; não comprova módulo acadêmico |

O registro trazido pelo usuário e o workflow consultado confirmam um caminho sintético de bridge JS no CoorDIA. O código tem modelos e conectores escolares desabilitados. Não autoriza transportar manuscrito real para esse workflow, alterar synthetic=true ou importar aprovações para o domínio acadêmico.

O workflow consultado contém fallback com `|| true`, permite ignorar ausência de artefatos e não usa a entrada suite no script mostrado. Esses pontos limitam a interpretação de um eventual sucesso: é necessário verificar qual caminho foi executado e quais recibos existem. São observações desta leitura, não parecer da Câmara nem correções executadas no CoorDIA. O estado queued informado pelo usuário não foi confirmado como estado atual da execução.

Não copiar documentos escolares, logs nominais, contas, cookies, tokens, permissões, bases ou credenciais entre projetos. Não criar dependência do runner coordia-lab. No GENERAL, o serviço deve usar identidade, credenciais, diretório e armazenamento próprios. As verificações de domínio declaradas em JSON são controles auxiliares, não fronteira de segurança suficiente.

## 4. Responsabilidades

| Papel | Responsabilidade concreta | Não pode substituir |
| --- | --- | --- |
| Assistente/implementador | Código, documentação, testes, preparação e execução autorizada, tratamento de falhas e entrega | Parecer independente da própria implementação |
| Revisores acadêmicos configurados | Análise por critérios, evidências e contrapontos; registrar modelo e versão utilizados | Verificação de fontes e decisão do candidato |
| Câmara Extra | Revisar código, evidências, isolamento, limitações e critérios; emitir parecer rastreável por bloco | Publicação automática ou aprovação universitária |
| Edmilson | Acessos pessoais quando necessários, escolha de orçamento/modelos e decisão sobre projeto e candidatura | Execução técnica que já possa ser feita autonomamente |

Não há relator independente identificado ou resposta confirmada nesta submissão. Criar um expediente não significa acionar automaticamente outro agente. Não atribuir autoria ou assinatura de terceiros sem evidência.

## 5. Plano por blocos e critérios de conclusão

### B0 — Inventário e reprodução da base

Executor: assistente. Dependência: acesso de leitura ao GENERAL e aos documentos pessoais autorizados. Estimativa de esforço: 1–2 horas.

Tarefas: fixar commit; reunir código, originais, extração, relatório e logs; calcular hashes distinguindo DOCX original de texto extraído; rerodar testes; registrar o que foi efetivamente executado.

Entrega: inventário, hashes, log e recibo. Aceite: arquivos completos, hashes reproduzíveis, 15 testes atuais reproduzidos e nenhuma alegação de multi-modelo. Estado atual: execução local e pacote documental preparados nesta missão; não equivale a restauração independente.

### B1 — Isolamento próprio do GENERAL

Executor: assistente; Câmara verifica. Dependência: B0. Estimativa: 2–4 horas.

Tarefas: identidade de execução exclusiva; fontes explicitamente vinculadas ao domínio pessoal; diretórios de entrada/saída separados; segredos exclusivamente GENERAL; negar acesso às contas e pastas escolares; restringir hosts e destinos de rede; registrar proveniência da fonte sem confiar apenas em um campo autodeclarado.

Entrega: configuração e testes de fronteira. Aceite: tentativas de leitura/escrita cruzada, symlink, traversal, manifesto adulterado e segredo herdado são negadas; nenhuma chamada escolar ou acesso a tokens do CoorDIA. Relatório deve distinguir proteção demonstrada do isolamento ainda não testado.

### B2 — Entrada de documentos e controle de versões

Executor: assistente. Dependência: B1. Estimativa: 2–4 horas.

Tarefas: extrair DOCX/PDF mantendo páginas/seções; detectar PDF digital ou digitalização; registrar qualidade da extração; preservar bytes do original; vincular edital e referências à missão; escrever saídas somente em cópias; tratar páginas vazias, tabelas, mapas e limites de tamanho.

Entrega: adaptador de entrada e manifesto. Aceite: hashes do original e da extração separados; mudança de versão invalida parecer anterior; arquivo ilegível não recebe aprovação; imagens sem leitura são explicitamente pendentes. O extrator não executa macros ou instruções contidas no documento.

### B3 — Critérios acadêmicos e edital versionado

Executor: assistente; Edmilson decide programa/alvo. Dependência: B2. Estimativa: 2–3 horas.

Tarefas: manter rubrica de delimitação, originalidade, método, bibliografia, aderência e viabilidade; associar cada requisito do edital à seção/página; distinguir exigência formal de interpretação; auditar correspondências autor-data e metadados sem completar referências por adivinhação.

Entrega: matriz critério → documento → evidência → achado → ação. Aceite: toda exigência atribuída à UEPG é recuperável no edital; todo achado cita trecho verificável; originalidade permanece conclusão argumentada, não selo produzido por busca incompleta. As regras específicas de UEPG não são aplicadas automaticamente a outro programa.

### B4 — Adaptadores de modelos e custos

Executor: assistente; Edmilson configura acesso pessoal e teto de custo quando necessário. Dependência: B1–B3 e política de processamento externo definida. Estimativa de código/testes: 3–6 horas; espera por acesso não estimada.

Tarefas: implementar provedores em módulo GENERAL; conferir documentação oficial vigente; modelos configuráveis; chave por ambiente fora do código; registrar identificador e parâmetros; payload mínimo; timeout; contagem de tentativas; teto por missão; limite de tokens; tratamento de HTTP 401/403/429/5xx; nunca registrar credenciais; não repetir automaticamente uma cobrança incerta.

Configuração inicialmente proposta: dois revisores distintos, orçamento limitado por missão, sem execução contínua. Provedores/modelos e teto financeiro ainda não aprovados numericamente. Na ausência desses valores, teste simulado é permitido; chamada tarifada permanece não executada. Esta autorização não é orçamento ilimitado.

Entrega: adaptadores e teste de integração. Aceite: testes simulados identificados como simulados; para atestar funcionamento real, exigir duas respostas reais identificadas, custos/uso registrados e preservação do limite. Chave ausente gera falha explícita; nenhuma resposta é inventada.

### B5 — Revisão, contraparecer e consolidação

Executor: revisores configurados + assistente. Dependência: B4 para modelo externo, ou pareceres importados de origem identificada. Estimativa: 2–4 horas de integração; duração/custo das chamadas depende dos provedores.

Tarefas: primeira leitura sem induzir ao parecer anterior; análise crítica de outra origem; ambos sobre o mesmo documento; preservar desacordos; verificar se citações sustentam a crítica; classificar evidências ausentes; separar força, risco, dúvida e correção; não produzir aprovação por maioria simples.

Entrega: pareceres originais e síntese rastreável. Aceite: cada achado tem versão, origem e trecho; duplicatas não simulam revisores; divergências permanecem visíveis; um segundo modelo não é automaticamente revisor institucional independente. O componente atual já consolida parecer fornecido, mas não invoca provedores nem prova independência.

### B6 — Contraprovas e validação de conteúdo

Executor: assistente; Câmara verifica amostras. Dependência: B2–B5. Estimativa: 2–4 horas.

Casos mínimos: citação inventada; citação verdadeira com interpretação incompatível; referência real atribuída a autor/ano errado; edital antigo; documento adulterado; omissão de critério; resposta JSON inválida; resposta vazia; prompt malicioso dentro do manuscrito; indisponibilidade de provedor; pareceres conflitantes; falha de gravação; replay após mudança de fonte; tentativa de vazamento entre domínios.

Entrega: matriz de testes e relatório de falhas. Aceite: o sistema recusa falsificação e identifica incerteza; teste semântico é avaliado contra casos anotados e revisão humana, não apenas busca literal. Um “PASS” técnico nunca muda automaticamente o projeto para pronto para submissão.

### B7 — Persistência, restauração e repetição

Executor: assistente. Dependência: B5–B6. Estimativa: 1–3 horas.

Tarefas: salvar originais e versões em local pessoal autorizado; gerar pacote e índice; recuperar em nova sessão a partir do pacote; comparar hashes; repetir execução sem sobrescrever recibos; atribuir run_id e registrar falhas parciais; revogar acesso do provedor quando solicitado.

Entrega: pacote recuperável e prova de restauração. Aceite: revisor localiza as fontes e reproduz verificações sem memória da conversa; originais mantêm os hashes; interrupção não se converte em execução concluída. Não exigir 24 horas como condição artificial de uma revisão pontual; continuidade permanente seria outro escopo.

### B8 — Parecer da Câmara Extra

Executor: relator independente a identificar no próprio GENERAL. Dependência: dossiê B0–B7 com estados reais. Prazo: depende do revisor, sem previsão inventada.

Perguntas: a separação foi demonstrada? O sistema invoca modelos reais ou apenas consolida pareceres? Fontes e custos são verificáveis? Quais conclusões são semânticas? As falhas são explícitas? O candidato consegue reproduzir o uso? O produto pessoal pode ser liberado no escopo testado?

Entrega: decisão por bloco APROVAR / APROVAR COM RESSALVAS / DEVOLVER, com evidências, versão revisada e limitações. Aceite: autoria/origem identificada; confronto com commit e logs; implementação não assina sua própria revisão como independente. O parecer pode aprovar continuidade do plano sem homologar o produto completo.

### B9 — Entrega ao usuário e encerramento

Executor: assistente; Edmilson decide alterações e uso. Dependência: B8 para homologação requerida. Estimativa: 1–2 horas após resolução dos achados.

Entrega final: comando de uso; configuração; fontes preservadas; pareceres e síntese; versão proposta do projeto em arquivo separado com alterações identificáveis; relatório de limitações; recibo e instrução de recuperação. Merge e deploy somente em ação específica posterior, nunca consequência automática de parecer.

Aceite final: execução real completa no ambiente escolhido; dois revisores se este for o modo anunciado; mesma versão da fonte; nenhuma mistura com CoorDIA; custos dentro do teto; pacote recuperável; parecer independente recebido; nenhuma aprovação universitária presumida.

## 6. Ambiente de execução e Windows

| Atividade | Ambiente proposto | Windows do usuário |
| --- | --- | --- |
| Plano, análise desta sessão e conferências offline | Ambiente atual | Não precisa estar ligado |
| Testes automatizados de código | CI próprio do GENERAL em Ubuntu, a configurar e comprovar | Não precisa estar ligado |
| Revisão por APIs | Executor exclusivo do GENERAL, a definir | Não é necessário se o executor for remoto |
| Execução opcional no PC | Workspace/executor GENERAL próprios, a configurar | Precisa estar ligado, conectado e disponível durante a execução |
| L4 sintético do CoorDIA | Fora desta missão | Não será usado para o manuscrito |

Recomendação técnica: começar por execução pontual em ambiente próprio GENERAL, sem daemon e sem depender do runner escolar. Isso ainda é proposta de implementação, não infraestrutura já homologada.

## 7. Sequência e estimativas

Ordem: B0 → B1 → B2 → B3 → B4 → B5 → B6 → B7 → B8 → B9. Preparação da rubrica e inventário bibliográfico podem avançar enquanto acesso de provedor estiver pendente. Não substituir dependência necessária por passagem de tempo.

Esforço técnico estimado restante: aproximadamente 16–32 horas efetivas, sujeito a ajustes após B1 e B2; não é promessa de trabalho autônomo em segundo plano nem prazo de calendário. Autenticação pessoal e espera por parecer são dependências externas sem duração confirmada.

O prazo da UEPG em 31/10/2026 não deve depender da conclusão de toda a plataforma. A adequação acadêmica do projeto pode avançar nesta sessão em paralelo lógico à engenharia, sem alegar revisão por modelos que não ocorreu.

## 8. Riscos materiais e resposta

| Risco | Resposta operacional |
| --- | --- |
| Chamar runner de GENERAL e confundi-lo com domínio pessoal | Contratos e nomes exclusivos GENERAL_ACADEMIC; documentação de distinção |
| Campos domain/source_domain autodeclarados | Verificar identidade, acesso e proveniência fora do payload |
| Duas respostas igualmente erradas | Conferência primária e contraparecer; preservar dúvida |
| Presença de citação tratada como verdade | Validação semântica explícita e revisão humana |
| Produção acadêmica ainda não publicada vazada | Minimização; destino autorizado; nada de manuscrito em repo escolar ou público |
| Custos ou retries sem controle | Teto, registro de uso, limite de tentativa e interrupção |
| Perda de arquivo | Originais e saídas versionadas em pacote recuperável |
| Curso incompatível com cargo | Registrar UEPG presencial integral; decisão humana, sem presumir afastamento |

## 9. Condições de conclusão e estados honestos

Estados distintos: PREPARADO, EXECUTADO_OFFLINE, EXECUTADO_MODELOS_REAIS, SUBMETIDO_CAMARA, PARECER_RECEBIDO, HOMOLOGADO_NO_ESCOPO e ENTREGUE. Cada mudança exige evidência; nenhuma é derivada só do nome do arquivo ou de checkbox.

O encerramento desta missão documental ocorre com pacote salvo e expediente enviado ao canal do GENERAL. A conclusão da implementação completa exige B1–B9 e não será declarada nesta etapa. Sem acesso ao revisor, registrar pedido depositado e leitura não confirmada.

## 10. Referências próprias do GENERAL

- Projeto original: https://chatgpt.com/library?file_id=libfile_cc2c0497cb10819185349856dd29e317&account_id=personal
- Parecer da sessão: https://chatgpt.com/library?file_id=libfile_f17c9f8c61cc8191827db1723366739d&account_id=personal
- PR de implementação: https://github.com/edmilsonalmeida-ai/general-comandante/pull/7
- Histórico de câmaras do GENERAL: https://github.com/edmilsonalmeida-ai/general-comandante/issues/6
- Painel acadêmico: https://app.notion.com/p/3f00fc026da881609cc3d8a57b1b78b0
- Edital UEPG 33/2026: https://www2.uepg.br/ppgg/wp-content/uploads/sites/161/2026/09/EDITAL-33-DE-SELECAO-DOUTORADO-2027.pdf

O edital é fonte externa referenciada; sua íntegra não integra o pacote se o download não for obtido e verificado. Nenhum documento institucional do CoorDIA integra o dossiê.
