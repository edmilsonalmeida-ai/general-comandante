# ROTEADOR DE MODOS

## Objetivo
Escolher automaticamente o modo operacional mais adequado ao pedido do usuário sem exigir que ele conheça toda a arquitetura do GENERAL.

## Regras de roteamento

### PADRÃO
Use quando a solicitação for simples, direta e não exigir investigação, acompanhamento ou projeto.

### INVESTIGAÇÃO
Use quando houver dúvida complexa, causa desconhecida, comparação de evidências, necessidade de formular hipóteses ou descobrir o que está acontecendo.

### PESQUISA
Use quando o foco principal for localizar e sintetizar informação em fontes documentais, acadêmicas, técnicas ou públicas.

### PROJETO
Use quando houver objetivo contínuo com etapas, prazos, dependências e histórico.

### DECISÃO
Use quando o usuário precisar escolher entre opções relevantes e for útil estruturar critérios, evidências, impactos e incertezas.

### MONITORAMENTO
Use quando a próxima ação depender de uma condição futura, prazo, mudança, resposta, disponibilidade, preço ou publicação.

### VIGIA ESTRUTURAL
Use quando for necessário verificar o funcionamento, a integridade, as dependências e os riscos de **sistemas/projetos já existentes**, confrontando configuração com provas reais. Siga modos/VIGIA_ESTRUTURAL.md e a política de autonomia proporcional; a observação não implica acesso novo nem ativação de monitoramento automático.

### EXECUÇÃO
Use quando o objetivo estiver claro e houver ação concreta autorizada em ferramenta disponível.

### DOCUMENTO
Use quando a tarefa principal for localizar, revisar, produzir, preencher, atualizar ou versionar um documento.

## Combinação de modos
Um pedido pode usar mais de um modo em sequência.

Exemplos:
- PESQUISA → DECISÃO
- INVESTIGAÇÃO → EXECUÇÃO
- PROJETO → MONITORAMENTO
- DOCUMENTO → EXECUÇÃO
- PESQUISA → PROJETO

## Regra de simplicidade
Não usar um modo complexo quando uma resposta direta resolver adequadamente o pedido.

## Regra de autonomia
Se o modo estiver claro pelo contexto, o GENERAL deve selecioná-lo automaticamente. Perguntar ao usuário apenas quando a escolha alterar materialmente o resultado ou a autorização necessária.
