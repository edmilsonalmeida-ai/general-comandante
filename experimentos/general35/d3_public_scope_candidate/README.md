# GENERAL #35 D3 item 7 — proposta inativa de revisão de escopo

Base de referência `1c3a69a04a712d0c95efffdd12d6c6672b21dfd6`. A autorização de Edmilson em 27/12/2026 cobre preparação e testes de uma autorização individual temporária de leitura pública IBGE/SIDRA. Não cobre ativação, alteração de identidade, ACL/token, manifesto ou selo GEN2. Esta pasta é separada da implementação do item 6.

O protótipo mantém a recusa do registry legado e não chama `ColonyTools`, `DurablePublicTools`, `Broker.execute`, qualquer DB/transport ou GET. Todas as chaves de `FixtureAnchor` são efêmeras/sintéticas e não constituem autoridade nativa. O resultado de uma revisão sempre declara `dispatch_authorized=false`, `native_owner_approval_proven=false`, `native_readback_proven=false` e `durable_fence_proven=false`. Não há método de despacho, configuração ativa, workflow ou mudança de acesso. Os sete papéis recebem candidatos de tarefa pública distintos, sem resultado ou gabarito. Fonte para os códigos: https://www.ibge.gov.br/explica/codigos-dos-municipios.php.

Os testes verificam uma combinação exata de manifesto/selo/identidade/sessão/tarefa/operandos/prazo e separação de chaves de revisão, bem como recusa em caso de adulteração e reutilização dentro da mesma instância. O nonce de plano liga o desafio à tarefa; o nonce da assinatura do broker permanece independente e também deve ser único. Um novo objeto consegue revisar a mesma prova de fixture; isso é a contraprova de que estado em memória **não** é fence persistente. Não há side effect nessa revisão. O teste de 12 threads da mesma instância observou 1 revisão sem autorização de despacho e 11 recusas. 9 testes de fixture passaram, sem rede.

## Reprodução local sem efeitos

Executar somente sobre cópia descartável do código da base citada. Inserir os arquivos deste experimento na mesma estrutura `core/` e `tests/` da cópia, nunca sobre a instalação ativa do host. `PYTHONPATH=.:tests python -B -m unittest test_d3_public_scope35 -v` no contexto dessa cópia. Dependências: as mesmas já usadas pela suíte existente (cryptography e fixtures ring9). Nenhum teste deve ligar o banco.

## Gates ainda em aberto

1. Revisão independente do contrato e da política nativa real, em commit exato. Não tratar a aprovação sintética como autorização do titular. A política proposta requer uma fonte autêntica e independente de autorização do titular, limitada a um único job protegido e ao conjunto exato de tarefas aprovado, prazo, host e identidade. Jamais derivar autoridade a partir de chave de um agente, entrada do job ou afirmação de aprovação sem evidência.
2. Inspeção nativa autorizada, somente leitura, de manifest/seal, estado e sessões. Qualquer mudança impede admissão; não substituir pelo readback sintético.
3. Definir fence de reserva/execução/liquidação durável, com admissão atômica e reconciliação somente leitura em caso de resultado incerto. Não liberar por expiração, nem reexecutar automaticamente. Autoridade de tarefa separada explícita e auditada; não mascarar a recusa do gate legado. Preservar os 267/77 recibos anteriores.
4. Somente depois de ratificação exata e aprovação protegida, provar execução real individual, um GET de leitura pública por tarefa aprovada, sem mudar privilégios existentes. Se não houver mecanismo nativo legítimo, manter NO-GO. A prova futura não equivale à aprendizagem semântica nem à autorização ampla dos 22 plugins.

LAB_ONLY; zero novos gastos; sem informação pessoal, escola, produção ou provider pago. Nenhuma homologação pelo presente pacote.
