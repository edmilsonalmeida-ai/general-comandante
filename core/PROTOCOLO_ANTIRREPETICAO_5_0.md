# GENERAL 5.0 — Protocolo Antirrepetição (v1.0)
**Aprovado em 10/10/2026.** Aplica-se às missões técnicas do GENERAL e às integrações do CoorDIA, com bases e permissões separadas.

## Problema que motivou a regra
Durante a autorização Google Picker/Drive do CoorDIA, repetimos alterações de configuração sem demonstrar a causa raiz. Deploy e OAuth persistente funcionavam, mas o navegador rejeitava a chave de API. O erro `The API developer key is invalid` é um **sintoma**, não prova de qual restrição ou chave está incorreta. Não declarar a integração pronta até haver prova de seleção e autorização do arquivo.

## Cinco regras obrigatórias
1. **Diagnóstico antes da mudança:** recuperar histórico, comparar estado efetivo, classificar fato / hipótese / pendência e propor teste falsificável. Não solicitar alteração de usuário com base só em suposição.
2. **Automação com menor intervenção:** usar ferramentas autorizadas e executar o que puder. Intervenção humana somente para login, consentimento, direitos administrativos ausentes, pagamentos ou escolhas essenciais; nunca solicitar segredos pelo chat.
3. **Teste com evidência independente:** diferenciar `CONFIGURADO`, `TESTADO`, `VALIDADO`, `CONCLUÍDO`. Deploy `SUCCESS`, endpoint HTTP 200 e presença de variável não comprovam autenticação Google nem uso efetivo do Picker.
4. **Memória técnica versionada:** registro em repositório, sem segredos ou dados identificáveis: incidente, causa comprovada (ou desconhecida), tentativas, evidências, versão, rollback, responsável e próximo passo. Antes de repetir, consultar incidentes anteriores.
5. **Regra de interrupção:** após **uma** tentativa sem validação positiva, não repetir a mesma alteração ou novo deploy sem nova evidência. Reabrir hipóteses, comparar configuração de origem e destino e mudar para um teste diagnóstico controlado.

## Máquina de estados
`NÃO_VERIFICADO → CONFIGURADO → TESTE_SINTÉTICO_VALIDADO → TESTE_REAL_VALIDADO → CONCLUÍDO`.
A falha entra em `BLOQUEADO: causa específica/hipótese`. Um passo não promove automaticamente o seguinte. Quando o teste real não é possível, usar `PARCIALMENTE_CONCLUÍDO`, com a evidência pendente.

## Antes de editar
- Conferir se recurso/configuração existe; preservar cliente OAuth, volume, histórico e Git.
- Listar **qual variável/campo é afetado**, sem revelar o valor.
- Estabelecer a hipótese, o teste de confirmação, impacto, rollback e critério verificável.
- Se não houver acesso à plataforma, reconhecer limite e pedir **uma única intervenção necessária**, não vários testes por tentativa.

## Matriz de evidências — integração Google Picker
| Sinal | Pode provar | Não prova |
|---|---|---|
| Deploy SUCCESS | processo implantado | chave aceita / Drive autorizado |
| `GOOGLE_PICKER_API_KEY` presente | variável cadastrada | chave correta/sem restrições incorretas |
| GET `/drive/select` 200 | página acessível ao operador | abertura real do Picker |
| Picker abre no navegador | SDK e chave funcionaram naquele navegador | acesso persistente do servidor à Base Mestra |
| `COORDIA_PICKER_PROOF stage=synthetic` | prova sintética validada no servidor | Base Mestra validada |
| `COORDIA_PICKER_PROOF stage=base` | validação de metadados da Base no servidor | células escolares integradas/atualizadas |

## Limites e segurança
Não gravar senhas, tokens, API keys, cookies, dados pessoais de estudantes, prontuários ou documentos escolares nos repositórios. Google Cloud, Railway e Drive podem exigir aprovações próprias. Manter GENERAL pessoal e CoorDIA institucional separados. Testes devem usar exclusivamente dados sintéticos; Ômega segue READ_ONLY. Não ativar faturamento, ampliar escopos, compartilhar arquivos ou executar migrações por conveniência.

## Critério de aceite
Uma missão técnica só é `CONCLUÍDA` quando todos os testes da finalidade solicitada forem executados e documentados com evidências atuais. Ao encerrar, relatar: **o que foi alterado, o que foi validado, o que não foi validado, o que não foi tocado, a próxima ação**. Nunca prometer 100% de ausência de falhas externas.
