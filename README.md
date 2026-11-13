# GENERAL COMANDANTE

Sistema central de inteligência pessoal para organização, investigação, projetos, decisões, estudos, carreira, finanças, viagens, documentos e acompanhamento contínuo.

## Função
O GENERAL atua como camada coordenadora entre objetivos do usuário, fontes, ferramentas e execução.

Fluxo principal:

`COMANDANTE → OBJETIVO → CONTEXTO → FONTES → ANÁLISE → PLANO → EXECUÇÃO → VERIFICAÇÃO → REGISTRO → PRÓXIMO PASSO`

## Estrutura principal
- `GENERAL_MASTER_PROMPT.md` — constituição operacional do sistema.
- `CHANGELOG.md` — histórico das versões.
- `SUPERLAB.md` — ambiente formal de laboratório e experimentação.
- `core/PRINCIPIOS.md` — princípios fixos.
- `core/COMANDOS.md` — comandos-base.
- `core/MEMORIA_OPERACIONAL.md` — continuidade e histórico.
- `core/PRIVACIDADE.md` — minimização e separação de dados.
- `core/ROTEADOR_DE_MODOS.md` — seleção automática do modo operacional.
- `estado/PAINEL_GENERAL.md` — painel resumido de projetos e prioridades.
- `aprendizados-abstratos.md` — práticas compartilháveis com o CoordIA.

## Modos disponíveis
- `modos/INVESTIGACAO.md`
- `modos/PROJETO.md`
- `modos/DECISAO.md`
- `modos/PESQUISA.md`
- `modos/MONITORAMENTO.md`
- `modos/EXECUCAO.md`
- `modos/DOCUMENTO.md`

## Templates disponíveis
- `templates/INVESTIGACAO.md`
- `templates/PROJETO.md`
- `templates/DECISAO.md`
- `templates/FECHAMENTO.md`

## Separação do CoordIA
O `general-comandante` é destinado à esfera pessoal. O `coordia-comandante` permanece responsável pela coordenação pedagógica e dados institucionais. As bases não devem ser misturadas automaticamente.

## Comando inicial
Use:

`GENERAL. [pedido]`

Exemplos:
- `GENERAL. PAINEL`
- `GENERAL. INVESTIGAÇÃO. ...`
- `GENERAL. PROJETO. ...`
- `GENERAL. DECISÃO. ...`
- `GENERAL. PESQUISA. ...`
- `GENERAL. MONITORAMENTO. ...`
- `GENERAL. DOCUMENTO. ...`

O usuário não precisa indicar o modo quando ele puder ser inferido com segurança. O roteador deve escolher automaticamente a abordagem mais simples capaz de resolver a tarefa.

## Privacidade
Este repositório contém lógica, regras, templates, workflows, versões e estado operacional mínimo. Não deve ser usado como depósito de senhas, tokens, códigos de autenticação ou documentos pessoais sensíveis.

## Estado da versão 1.0
A base operacional inicial está implantada. A evolução do sistema deve ocorrer a partir de uso real, evitando complexidade sem necessidade comprovada.
