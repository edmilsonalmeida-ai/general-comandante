# Conselho · Conferência da tabela do Ciclo 1

A tabela de origem atribuiu PASS às três funções em 22/12/2026. As quantidades abaixo foram conferidas por leitura do SQLite. A última coluna aplica os critérios do [plano da #35](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-7946409611).

| Identificador | Entregas | Avaliações com 100 e itens críticos aprovados | Práticas | Pareceres CON-REV | Tabela de origem | Aprovação individual na #35 |
|---|---:|---:|---:|---:|---|---|
| ENG-CODE | 5 | 5 | 1 | 2 | PASS | Pendente |
| MIC-LEDGER | 5 | 5 | 1 | 2 | PASS | Pendente |
| GEN-COORD | 5 | 5 | 1 | 2 | PASS | Pendente |
| Total | 15 | 15 | 3 | 6 | 3 linhas | 0 novas homologações |

## O que falta demonstrar

- Nas cinco lições, o hash de resposta por lição é igual para os três identificadores. As 15 avaliações têm o mesmo horário, com precisão de um segundo, e o mesmo ID de avaliação. Esses dados não permitem atribuir respostas independentes nem medir retenção posterior.
- Cada prática aponta para uma lição ausente das entregas ao respectivo participante. A de ENG-CODE cita L-B1-001, a de MIC-LEDGER cita L-PER-001 e a de GEN-COORD cita L-MIC-001. Os rótulos das ferramentas descrevem testes e arquivos locais. Faltam recibos das chamadas individuais aos plugins.
- O nome CON-REV foi usado nos seis pareceres. Para concluir G5, é preciso comprovar a autoria e a independência da revisão.

A consulta abaixo reproduz a lista de vínculos ausentes na base de origem em modo somente leitura.

```sql
SELECT p.agent_id, p.lesson_id
FROM practices AS p
WHERE NOT EXISTS (
  SELECT 1 FROM deliveries AS d
  WHERE d.agent_id = p.agent_id AND d.lesson_id = p.lesson_id
)
ORDER BY p.agent_id;
```
