# Micélio do GENERAL · Ciclo 1

[Missão #35](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35) · [PR #40](https://github.com/edmilsonalmeida-ai/general-comandante/pull/40) · LAB

O diário guarda recibos verificados por participante, lição, versão e etapa. O participante precisa demonstrar compreensão e prática, passar por um teste posterior de retenção e obter revisão independente. O programa não envia mensagens a agentes nem autentica identidades por conta própria.

## Executar a suíte

Na raiz do repositório, com Python 3.12, execute

```sh
python -m unittest discover -s tests -v
```

Os testes usam dados sintéticos. O [workflow](.github/workflows/general-python-unit-tests.yml) executa o mesmo comando. Consulte as [notas de CI](docs/missoes/CI_CD_GITHUB_ACTIONS.md) para interpretar o resultado.

## Conferir a comunicação no LAB

O [guia do P0](docs/missoes/P0_COLONIA_LAB.md) mostra como conferir a associação entre pedido e resposta após uma interrupção. O [inventário público](docs/missoes/role_inventory35.json) mantém as nove funções sem vínculo. O ensaio usa identidades sintéticas e bancos temporários.

## Usar o diário

A implementação fica em [core/micelio_ledger.py](core/micelio_ledger.py). O caminho antigo do PR apenas reexporta os nomes. As duas interfaces usam a mesma classe e a mesma tabela. Para iniciar um piloto, o executor fornece um verificador confiável e recibos externos.

```python
from core.micelio_ledger import MicelioLedger, Receipt


def registrar_entrega(path, verify, agent_id, payload, source_ref, runtime, issuer, evidence, event_time):
    journal = MicelioLedger(path, verify, retention_delay=86400)
    receipt = Receipt(runtime, issuer, evidence, event_time)
    return journal.deliver(agent_id, "L-ISO-001", "1.0", payload,
                           source_ref=source_ref, receipt=receipt)
```

O [protocolo G6](docs/missoes/PROTOCOLO_APRENDIZAGEM_PERMANENTE_G6.md) descreve o que o verificador precisa conferir. Use uma base local dedicada. Não envie o SQLite ao repositório.

## Evidências do ciclo

- [Inventário das funções](docs/missoes/INVENTARIO_COLONIA_G0_20261222.md) e [nove lições com fontes e critérios](docs/missoes/CATALOGO_LICOES_G1_20261222.md)
- [Conferência do pacote](docs/missoes/CHECKPOINT_002_APRENDIZADO_20261222.md) e [tabela de resultados declarados](docs/missoes/TABELA_HOMOLOGACAO_CONSELHO_CICLO1_20261222.md)
- [Decisão de escopo](docs/missoes/DECISAO_ESCOPO_CICLO1.md) e [registro complementar para a missão](docs/missoes/COMENTARIO_ISSUE_35_CHECKPOINT_002.md)
