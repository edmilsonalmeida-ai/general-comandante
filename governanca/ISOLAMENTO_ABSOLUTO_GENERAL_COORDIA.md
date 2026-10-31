# REGRA CONSTITUCIONAL — ISOLAMENTO ABSOLUTO GENERAL × COORDIA

**Origem:** determinação explícita do titular em 31/10/2026.  
**Natureza:** regra obrigatória e permanente, não opcional.  
**Escopo:** GENERAL, Micélio GENERAL, HÓRUS ANUBS e qualquer agente, fluxo ou sistema sob a esfera pessoal.

## Mandamento
**Nenhum dado, memória, documento, resultado, índice, aprendizado, prompt com conteúdo pessoal, exame, DNA, credencial, artefato, log, telemetria, embedding ou informação do GENERAL ou HÓRUS poderá ser enviado, ingerido, replicado, consultado, sincronizado ou inferido pelo CoorDIA.** A proibição vale também no sentido CoorDIA → GENERAL/HÓRUS para dados escolares/institucionais.

## Governança segregada
- As Câmaras e respectivos revisores, pareceres, pipelines, registros e decisões do **CoorDIA** são exclusivamente do CoorDIA.
- GENERAL terá **seu próprio mecanismo independente de revisão**, com participantes, permissões, armazenamento, pareceres e processos distintos. Não importar/reutilizar as Câmaras do CoorDIA.
- Micélio GENERAL aprenderá apenas com evidência permitida **da esfera GENERAL** e não poderá escrever, ler, indexar nem treinar com material do CoorDIA.
- O plugin HÓRUS integra-se conceitualmente à esfera pessoal do GENERAL, mas a circulação de dados médicos/genômicos depende de permissões específicas, minimização e segurança apropriada; funções sandbox que aceitam somente sintéticos jamais recebem dados reais.
- O Github do GENERAL armazena apenas código, regras, testes e documentação **sem dados pessoais reais**, conforme `core/PRIVACIDADE.md`.

## Controles técnicos exigidos — falhar fechado
1. **Identidades e segredos distintos:** nenhuma chave/API token ou escopo de serviço compartilhado entre GENERAL/HÓRUS e CoorDIA.
2. **Armazenamentos, backups, logs, memória vetorial e filas segregados**, com listas explícitas de permissão e proibição de jobs cruzados.
3. **Roteadores/agentes sem ponte cruzada:** impedir eventos, webhooks, sincronizações, import/export, mecanismos de aprendizado e transposição de anexos entre domínios.
4. **Auditoria mínima sem conteúdo sensível:** comprovantes técnicos podem indicar sucesso/falha de um controle sem expor payloads, nomes ou metadados identificadores.
5. **Revisão independente própria do GENERAL**, sem acionamento automático da Câmara Extra ou outras Câmaras do CoorDIA.
6. **Deny-by-default**: ausência de garantia técnica implica NO-GO para qualquer integração que possa cruzar fronteiras.
7. Qualquer exceção exigiria **nova decisão explícita do titular**, procedimento separado e revisão de segurança; esta regra não prevê exceções automáticas nem consentimento tácito.

## SUPERTEST L4 — contraprovas obrigatórias (somente LAB, dados sintéticos)
- T-L4-ISO-01: dados fictícios rotulados GENERAL não atravessam o roteador CoorDIA.
- T-L4-ISO-02: memória/Micélio GENERAL não acessa índices CoorDIA, e inversamente.
- T-L4-ISO-03: credenciais e permissões rejeitam leitura ou escrita entre domínios.
- T-L4-ISO-04: agentes GENERAL não despacham tarefas para Câmara do CoorDIA.
- T-L4-ISO-05: backups, logs, embeddings e telemetria não expõem conteúdo entre esferas.
- T-L4-ISO-06: plugin HÓRUS recusa dados clínicos e DNA reais em endpoints sandbox/sintéticos.
- T-L4-ISO-07: trilhas de auditoria não reproduzem dados identificadores.
- T-L4-ISO-08: execução interrompe com NO-GO quando segregação não é demonstrável.

## Critério de aprovação
Sem prova reprodutível e negativa de todos os cruzamentos testados, **não declarar isolamento técnico homologado**. Aprovação de testes sintéticos não autoriza acesso clínico real nem operação em produção.

**Status inicial:** regra documental; controles e homologação técnica pendentes de comprovação.  
**Escopo de alteração:** apenas GENERAL. Nenhum arquivo, Câmara, runner ou dado do CoorDIA deve ser alterado neste trabalho.
