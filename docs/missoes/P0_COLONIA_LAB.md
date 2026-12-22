# Colônia P0 · Cadastro e retomada no LAB

[Missão #35](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35) · [Plano P0](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-7947121991) · [Caixa postal e autoridade local](GENERAL-APRENDIZADO-35-CANAL-LAB.md)

O ensaio verifica se a caixa postal entrega uma única resposta quando o processo termina depois de gravá-la e antes de confirmar o pedido. A identidade, o conteúdo da tarefa e as chaves do ensaio são sintéticos. A homologação dos integrantes históricos permanece em aberto.

## O que veio do pacote

O arquivo `colonia-p0.tar.gz` tinha 12.059 bytes e SHA-256 `8968950cb12e06f7eb7e13d7ea431b78622e8151c30166e6b888d849e677b964`. Seus 34 testes passaram no Python 3.12. Dos nove papéis, cinco vinham marcados como operacionais, três como bloqueados e um como documentado. O teste original de diálogo escrevia os dois lados na mesma execução. Em outro ensaio, quatro processos Python recuperaram o pedido e a resposta após interrupção antes do envio da resposta.

| Achado na reprodução do pacote | Decisão no PR #40 |
|---|---|
| Um mesmo chamador escolhia os dois remetentes. Dois pares conseguiam usar a mesma conversa. | A caixa verifica o participante e deriva do pedido o destino e o plugin da resposta. |
| Repetir o envio criava outra resposta. | O banco aceita um único vínculo por pedido. Uma repetição idêntica com nova autorização retorna `False`. Um conflito desfaz a transação. |
| Um ID duplicado substituía o anterior. Um erro deixava o cadastro parcialmente gravado. Reimportar a lista reativava um papel bloqueado. | A validação de todo o manifesto precede o uso. Carregar dados não altera os vínculos nem as permissões do banco. |
| O diário e a interface de compatibilidade já estavam no PR. | Mantivemos um único Micélio, a caixa postal existente e o fluxo de testes do PR. |

## Como usar a configuração

O [inventário público](role_inventory35.json) mantém nove funções com estado `UNBOUND`. A lista não concede acessos. O host mantém em local privado uma revisão com `version` e `agents`. Cada registro contém `agent_id`, `role`, `status`, `runtime_binding`, `memory_ref` e `capabilities`. A função deve constar do inventário. IDs, vínculos ativos e referências de memória são únicos entre participantes. Os identificadores são opacos. Não os interprete como caminhos ou comandos.

- `DOCUMENTED` e `BLOCKED` exigem vínculo nulo e impedem as operações do participante. O administrador autorizado ainda pode revogar permissões.
- `BOUND` exige um vínculo. Toda operação também exige autorização atual do host. Os escopos de administração ficam separados dos escopos do participante.
- A versão, o vínculo, a referência de memória e, nos envios, o vínculo do destino integram os campos autenticados. A autoridade confere se o ambiente de execução do participante corresponde ao do manifesto.

O host carrega uma revisão validada e usa a mesma política em todos os processos que abrem a base.

```python
from core.colony_registry import ColonyRegistry
from core.learning_mailbox35 import LearningMailbox

def abrir_caixa(caminho_privado, banco, autoridade):
    registros = ColonyRegistry.load_manifest(
        caminho_privado, inventory_path="docs/missoes/role_inventory35.json"
    )
    return LearningMailbox(banco, autoridade, registry=registros)
```

O emissor autorizado inclui o retorno de `registros.context(action, subject, plugin=plugin, recipient=recipient)` nos campos da operação. [Os testes](../../tests/test_colony_p0.py) mostram o formato. A API anterior sem `registry` continua disponível para clientes anteriores. Cabe ao host usar o manifesto em todos os acessos do P0, atualizar os processos na troca de revisão e invalidar as sessões antigas. Validar nomes de memória não cria isolamento de armazenamento.

## Pedido, resposta e confirmação

1. `enqueue` grava a referência da tarefa. O emissor e o destinatário precisam ser diferentes.
2. `deliveries` lista apenas pendências do participante no plugin autorizado. Inclui o remetente e `in_reply_to`. A consulta `pending` conserva as quatro colunas anteriores.
3. `reply` exige autorização própria, o ID do pedido, o desafio, o ID da resposta e sua referência. O retorno exige permissão para o plugin nas duas pontas. O banco mantém o vínculo em `learning35_replies`, sem reescrever a tabela antiga.
4. `acknowledge` confirma o recebimento de cada mensagem separadamente. Após uma interrupção, use autorizações novas para conferir o estado. A mesma operação local pode ser reconciliada com os mesmos IDs. Um efeito externo incerto exige consulta ao provedor antes de qualquer reenvio.

## Reprodução

Na raiz do repositório, com Python 3.12, rode os ensaios do P0 e depois a suíte completa.

```sh
python -m unittest discover -s tests -p 'test_colony_p0.py' -v
python -m unittest discover -s tests -v
```

O primeiro processo cria uma referência aleatória e conserva o resultado esperado. O segundo lê o pedido, calcula um resumo da referência, grava a resposta e termina com código 75 antes da confirmação. O teste suspende e restaura a permissão de leitura. O terceiro processo recupera o mesmo pedido e desafio, verifica a resposta já gravada e confirma a entrega. O quarto confere a resposta e confirma seu recebimento. O processo que executa cada etapa recebe apenas a chave do seu papel. Uma autorização já consumida é recusada.

Os quatro processos usam a mesma conta de laboratório. O ensaio cobre persistência local de mensagens e pontos de retomada. Ainda faltam identidades históricas verificadas, isolamento do ambiente e da memória individual, prática real com plugin por participante, retenção posterior e revisão independente.
