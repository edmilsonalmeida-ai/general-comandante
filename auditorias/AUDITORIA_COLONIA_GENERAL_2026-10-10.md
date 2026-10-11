# GENERAL — Auditoria de compatibilidade da Arquitetura Colônia 5.0

**Data:** 10/10/2026 — America/Cuiaba
**Escopo:** GENERAL pessoal — arquitetura e regras, **sem dados institucionais**.
**Parecer:** APROVAR COMO MODELO CONCEITUAL DE ORGANIZAÇÃO; EVITAR RECONSTRUÇÃO.
**Situação:** documento de auditoria, não uma integração em produção.

## 1. O que foi verificado
A versão 1.0 do GENERAL já define:
- Fluxo central `OBJETIVO → CONTEXTO → FONTES → ANÁLISE → PLANO → EXECUÇÃO → VERIFICAÇÃO → REGISTRO → PRÓXIMO PASSO`.
- Prompt Mestre (`GENERAL_MASTER_PROMPT.md`), roteador de modos (`core/ROTEADOR_DE_MODOS.md`), comandos, `core/MEMORIA_OPERACIONAL.md`, painel (`estado/PAINEL_GENERAL.md`).
- Funções multiagente lógicas: pesquisador, analista, arquivista, planejador, revisor, executor e GENERAL coordenador.
- Regras de privacidade, decisão humana, versões e `core/PROTOCOLO_ANTIRREPETICAO_5_0.md`.

**Conclusão:** tais funções já são as “castas do formigueiro” em linguagem técnica. Não duplicar agentes, prompts, projetos ou sistemas por trocar a nomenclatura.

## 2. Mapeamento incremental

| Proposta Colônia | Equivalente GENERAL atual | Decisão |
|---|---|---|
| Rainha pessoal / coordenação | GENERAL_MASTER_PROMPT + roteador de modos | PRESERVAR |
| Exploradoras | Modo PESQUISA/INVESTIGAÇÃO e ferramentas conectadas | PRESERVAR |
| Operárias | Modo EXECUÇÃO e tarefas autorizadas | PRESERVAR |
| Câmara de memória | MEMORIA_OPERACIONAL + projetos/painel + fontes originais | PRESERVAR |
| Cuidadoras | Revisor, anti-loop, critérios de fonte e conclusão | FORMALIZAR critérios |
| Soldadas | PRIVACIDADE + autorização humana + minimização | PRESERVAR |
| Engenheiras | PROJETO/DECISÃO + melhoria por feedback | APRIMORAR |
| Auditoras estruturais / Vigia | Acompanhamento disperso em verificações e registros | CRIAR MÓDULO LEVE |
| Centro de comando entre domínios | Não existe e não deve existir com acesso irrestrito | NÃO CRIAR |

## 3. Definição da Rainha

“Rainha” é **metáfora da continuidade e da coordenação**, não uma superconta capaz de tomar decisões irreversíveis ou acessar dados de outras esferas. O usuário continua autoridade final.

GENERAL e CoorDIA têm domínios independentes. Reutilizar métodos, práticas de auditoria, formatos e códigos genéricos é permitido; copiar automaticamente documentos escolares, credenciais, dados de estudantes, histórico ou Base Mestra não é.

## 4. Nova função proposta: VIGIA DO GENERAL

**Escopo exclusivo:** verificar integridade da arquitetura, coerência entre objetivos/etapas, estado de agendamentos, falhas de integrações, duplicações, versões, pendências e resultados sem tentar corrigi-los sem autorização.

Entradas permitidas: nomes de projetos, estados técnicos e evidências de ações dentro do domínio pessoal autorizado. Não agregar dados institucionais.

Saídas:
- mapa de componentes / dependências;
- relatório `operacional / degradado / bloqueado / não verificado`;
- hipótese de causa, evidência, menor teste e prioridade;
- registro do que funcionou, adaptar, integrar;
- sugestão de melhoria com custo, risco e rollback.

## 5. Plano de integração sem refazer o que existe

1. **Auditoria documental:** este registro; nenhum serviço novo.
2. **Observabilidade mínima:** usar comandos e ferramentas já conectados, com verificações read-only; só automatizar monitoramentos que demonstrem utilidade.
3. **Mapa de dependências:** reutilizar painéis de projetos e registrar onde estão fontes, scripts e responsáveis.
4. **Testes e confiabilidade:** integrar Protocolo Antirrepetição, controles de duplicidade e estados verificáveis.
5. **Evolução posterior por evidências:** somente depois decidir se um agente próprio é necessário; preferência por funções já disponíveis e custo marginal próximo de zero.

## 6. Critérios de bloqueio

- Nenhuma recriação de GENERAL nem reescrita do Prompt Mestre para mudar nome de módulos.
- Nenhuma fusão de contas, Drive pessoal/institucional, OAuth ou bases.
- Nenhum novo serviço Railway, custo de API ou expansão de permissões sem justificativa e autorização.
- Nenhum agente de auditoria com capacidade de apagar histórico, implantar código ou alterar dados por conta própria.
- Nenhuma conclusão baseada apenas em configuração sem teste de evidência independente.

## 7. Resultado e recomendação

**APROVADO COM CONDIÇÕES:** a Arquitetura Colônia se encaixa no GENERAL como **camada complementar de auditoria e autoavaliação**, não substituto do sistema. Implementação operacional, quando necessária, deve ocorrer com testes sintéticos, feature flags, registro e rollback.

**Esta auditoria não alterou os sistemas em produção, credenciais, agendamentos ou dados.**

## 8. Ratificação humana: autonomia proporcional — 10/10/2026

**APROVADA a arquitetura como evolução do GENERAL existente, com autonomia plena para atos verdes e atos amarelos seguros e homologados.** Ações que ameacem segurança, dados, custos, serviços em produção, acesso ou consequências jurídicas/institucionais continuam exigindo autorização. É vedado ao Vigia editar seus próprios controles. A política completa consta de [`core/POLITICA_AUTONOMIA_PROPORCIONAL_COLONIA_5_0.md`](../core/POLITICA_AUTONOMIA_PROPORCIONAL_COLONIA_5_0.md). A aprovação não cria serviços nem integra dados institucionais ao domínio pessoal.
