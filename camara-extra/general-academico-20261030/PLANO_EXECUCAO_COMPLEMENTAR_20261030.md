# GENERAL — Plano executivo complementar B0–B9
Protocolo: GENERAL-ACADEMICO-CE-20261030-001
Data: 30/10/2026 — America/Campo_Grande
Estado deste documento: ordem e plano depositados; não atesta execução pelo destinatário.

## Mandato e objetivo
Executar o plano completo já registrado em PLANO_COMPLETO_CAMARA_EXTRA_20261030.md. Este complemento atualiza a ordem de ação, os acessos, a recepção do scaffold e as condições de aceite; preserva o histórico. Objetivo final: fluxo acadêmico GENERAL reproduzível, com documentos preservados, análises por critérios e evidências, contraparecer, testes, entrega e parecer independente no escopo efetivamente examinado.

Executar tudo o que for possível com recursos e autorizações disponíveis. Construir, adaptar, reconstruir, corrigir, refatorar ou substituir componentes necessários mesmo ausentes do plano, justificando mudanças e preservando versões recuperáveis. Não parar por escolhas técnicas rotineiras. Se houver bloqueio externo, registrar e continuar nas etapas independentes. Não fingir execução remota ou trabalho em segundo plano.

## Base e evidências
- Original: PR #7, branch lab/general-academic-pilot-20261030; base de código 5f646b23730d30b639d7234e7470e766349e24db; documentação posterior também na branch.
- Conferência desta sessão: GitHub conectado como edmilsonalmeida-ai e PR #7 legível. O 404 foi relatado por outra integração; não é indisponibilidade universal comprovada.
- Base anterior: 15 testes locais; nenhuma chamada a modelos, revisão externa ou homologação L4 comprovada aqui.
- Relato do executor: scaffold 0.1.0-lab, 15/15, ciclo/recibo; mission_sha256 a77955d70001b49c1e6bba301c50b82fbad1d3ad115f981661499a007cbf74da. São informações recebidas, não reexecução desta sessão. O hash de missão não substitui hash do ZIP, código ou manuscrito.
- Windows informado ligado pelo titular; executor GENERAL e conexão ainda precisam ser verificados.
- “L4 acadêmico LAB” é classificação interna proposta; definir critérios e responsável. Não equivale a reconhecimento acadêmico ou aprovação universitária.

## Ordem de trabalho, responsáveis e aceites
| Bloco | Executor e ações | Entregas e aceite |
| --- | --- | --- |
| B0 Recepção e inventário | Executor técnico recebe ZIP/scaffold pelo canal privado, preserva bytes, identifica origem e compara árvore com PR #7, sem substituir cegamente | inventory.json, SHA256SUMS, comparação de código/dependências e log; separar hashes de missão, artefato, fonte e extração |
| B1 Acessos e isolamento | Executor diagnostica integração pela matriz de acessos; titular somente autentica/aceita convite quando exigido. Criar workspace/identidade/saídas GENERAL | prova de leitura, commit de branch e limites de conta/diretório; nenhuma credencial ou arquivo escolar herdado; ausência de acesso registra bloqueio preciso |
| B2 Versão candidata | Executor pode receber 0.1.0-lab como candidata, comparar/adaptar/integrar em lab/general-academico-20261030 ou nome livre documentado, preservar PR #7 e originais | nova branch/PR draft com commit e diferenças; original recuperável; versão candidata não é homologação |
| B3 Documentos e rubrica | Extrair DOCX/PDF com proveniência e limites; versionar edital alvo e seis critérios: delimitação, originalidade, método, bibliografia, aderência, viabilidade | originais intactos, extração com hash próprio, requisito→página/trecho→achado→ação; nenhum arquivo ilegível recebe aprovação |
| B4 CI e contraprovas | Implementar Actions Ubuntu próprio GENERAL e executar toda suíte descoberta; corrigir falhas, adicionar testes de lacunas reais | CI ligado ao commit, testes/0 falhas/0 skips na suíte obrigatória, log e artefatos; ausência de testes falha. Não limitar arbitrariamente a 15. Sem “|| true” mascarando falha |
| B5 Recibos verificáveis | Gerar receipt.json e hashes; registrar commit, comandos, runner, horários, contagens reais de testes e chamadas, limitações e artefatos. Contraprovar aprovação forjada, contagem adulterada e chamadas externas indevidas | resultado recalculável a partir das provas, nunca aprovado porque campo hidden_passed diz 15; operational_homologation=false até parecer competente. SHA não prova qualidade por si |
| B6 Revisão acadêmica e modelos | Executar conferências offline disponíveis; implementar adaptadores e testes simulados identificados; chamadas reais somente com acesso, destino autorizado e teto definido; registrar origem/modelo/versão | pareceres ligados à mesma fonte e evidências; dois pareceres distintos se anunciado multi-modelo; preservar divergências e verificar semântica, não só texto literal |
| B7 Windows e recuperação | Usar PC somente após verificar executor GENERAL próprio. Persistir e restaurar pacote; interrupção/retomada e isolamento. Seccomp/reboot opcionais conforme escopo | log de conexão/execução e recuperação; não acessar runner coordia-lab. Antes de etapa local dizer “O Windows precisa estar ligado para executar esta etapa.” Reboot somente após verificar tarefas em curso e autorização específica se puder interrompê-las |
| B8 Revisão independente | Revisor identificado, diferente do implementador, examina commit fixo, testes/recibos e casos semânticos; solicita correções que executor resolve | parecer FATO→PROVA→DECISÃO por bloco; origem, limites e escopo. Executor não assina homologação independente da própria alteração; segundo modelo não vira autoridade institucional automaticamente |
| B9 Entrega | Executor reúne código, instruções, fontes privadas, análises, proposta revisada separada e provas; documenta somente bloqueios externos reais | pacote recuperável, índice/hashes, links PR/CI/parecer; versão acadêmica proposta sem sobrescrever original; estado final por capacidade |

## Contraprovas mínimas
Documento adulterado; fonte CoorDIA; traversal/symlink; sobrescrita; quote inventada; quote verdadeira com interpretação incompatível; referência/edital incorreto; revisor duplicado; autoindependência; critério omitido; prompt malicioso no texto; payload inválido/vazio; falha de gravação; replay após troca de fonte; modelo indisponível; cobrança incerta sem retry cego; homologation=true indevido; contagem de testes forjada; chamadas externas em execução anunciada offline.
Para cada caso registrar entrada de teste, esperado, observado e evidência. Teste não executado fica pendente; teste implementado não é prova de execução.

## Ritmo e dependências
B0 e documentação podem avançar enquanto B1 estiver bloqueado. B2 depende de leitura/comparação da base; B4 depende de push/Actions. B3 e testes offline podem avançar sem API. B6 real depende de conta/provedor e teto; ausência disso não impede engenharia offline. B8 depende de revisor disponível e evidências fechadas. Não inventar prazo do revisor. Usar estimativas do plano original (16–32 horas de esforço técnico) apenas como planejamento sujeito ao inventário, sem promessa de execução automática contínua.

## Arquivos de entrega
README de uso; configuração de exemplo sem segredos; código e testes; workflow; matriz de critérios; inventory.json; SHA256SUMS; receipt.json; logs CI/local; relatório de diferenças do scaffold; pareceres com proveniência; parecer independente; pacote de restauração; fontes e proposta revisada somente no canal pessoal privado.
Manuscrito não entra no repositório por consequência desta ordem. O dossiê existente permanece disponível na Biblioteca pessoal, mas acesso externo não é presumido.

## Limites e estado final
Sem mistura GENERAL/CoorDIA; sem merge/deploy/publicação do manuscrito/envio universitário/gasto sem teto. Preservar original. Não solicitar senhas em mensagens.
Estados separados: TESTES_LOCAIS_VERIFICADOS, CI_VERIFICADO, REVISAO_ACADEMICA_EXECUTADA, PARECER_INDEPENDENTE_RECEBIDO, HOMOLOGADO_NO_ESCOPO. Não usar apenas APROVADO L4 para esconder escopo.
Ao concluir: o que executou; o que construiu/adaptou; commit/PR; CI e artefatos; achados corrigidos; parecer independente; limitações e bloqueios externos com responsável e ação exata.
