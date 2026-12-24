# GENERAL · Validação dos plugins da missão 44

## Integração de 24 de dezembro de 2026

A versão 0.2.0 incorpora a [revisão do PR 55](https://github.com/edmilsonalmeida-ai/general-comandante/pull/55#issuecomment-8029640629) e parte da implementação conjunta da [PR 54](https://github.com/edmilsonalmeida-ai/general-comandante/pull/54). A base inclui o protocolo da missão 35. A [interface](../../plugins/README.md) é pessoal por padrão. O vínculo autenticado fica em um módulo exclusivo do host privado.

| Componente | Decisão e teste |
| --- | --- |
| Transporte | Reutilizar o registro e os esquemas IBGE da versão principal. Recusar chamadas sem permissão por operação. Comparar os contratos em teste. |
| Demais catálogos | Fornecer planos e validar cópias públicas com os adaptadores da versão principal. Testar dados válidos e inválidos nas 12 operações locais. Sem POST, tráfego de OpenAlex, dados processuais ou transferências de microdados. |
| Avaliação | Conservar preparação e correção textual do piloto. Remover o despacho pago. A validação financeira e de etapas da missão 44 permanece em [connectors_l4.py](../../general_executor/connectors_l4.py). |
| Instalação | Pacote instalado em ambiente virtual. Sete servidores iniciados via stdio. O cliente descobriu as 16 ferramentas, testou uma por grupo e confirmou a recusa de DataJud. |
| Identidade | Exigir capacidade específica do manifesto e permissão do host. Testar assinatura, escopo, confirmação, duplicação, sessão fechada, revogação e recuperação. Testes locais com chaves efêmeras não autorizam uma identidade histórica. |
| Rede pessoal | O teste direto da versão 0.2.0 neste ambiente recebeu `transport_dns` no SIDRA. Não usar o resultado de outra via como recibo deste teste. |

### Reprodução

```bash
python -m pip install -r requirements-broker35.txt
export GENERAL35_TEST_PG_BIN="$(pg_config --bindir)"
test -x "$GENERAL35_TEST_PG_BIN/initdb"
python -m unittest discover -s tests -v
```

O CI executa os testes de PostgreSQL em banco temporário e não usa as credenciais do ambiente do GENERAL. Sem a variável de binários nativos, os dois ensaios PostgreSQL são pulados. Conferir o resultado no próprio [PR 55](https://github.com/edmilsonalmeida-ai/general-comandante/pull/55). O ensaio do cliente MCP segue os passos de instalação no manual e é separado do CI.

## Histórico do piloto de 22 de dezembro

Os [13 recibos públicos preservados](RECIBOS-FONTES44.json) documentam consultas da versão experimental anterior. O material jurídico retirado da distribuição não foi repetido. Resultados anteriores de microdados, coordenadas e buscas livres não demonstram essas funcionalidades na versão atual.

Na avaliação textual de 14 casos sintéticos, o GPT e as duas rodadas pelo chat do DeepSeek tiveram 14 acertos cada. O [registro](RESULTADO-L4-FONTES44.json) conserva os resumos e as limitações. O lote divulgado serve para regressão. Não constitui auditoria de software, recibo de provedor pago ou homologação de agentes. Micélio, Cérebro, Ciências e Engenharia participaram como funções temporárias. O papel Cérebro não existe como identidade separada no inventário público.

## Limites de aceitação

O acesso pessoal no ChatGPT é independente dos servidores MCP e das identidades da Colônia. Para declarar operação persistente, verificar o vínculo em host confiável, a execução com autorização específica, a recuperação da memória por nova sessão e a confirmação independente dos efeitos. Não há inscrição automática nem migração de banco nesta entrega.
