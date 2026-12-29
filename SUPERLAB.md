# SUPERLAB — Ambiente de Laboratório do GENERAL

**Versão:** 1.0  
**Data:** 2026-11-13  
**Status:** Ativo

## O que é o SUPERLAB

O SUPERLAB é o ambiente formal de experimentação, auditoria e validação técnica do GENERAL Comandante.

Ele permite testar novos modos, protocolos, integrações e automações sem comprometer a estabilidade do sistema pessoal.

## Princípios

1. **Experimentar antes de promover**
2. **Isolamento total** do CoordIA institucional
3. **Evidência obrigatória**
4. **Minimização de dados**
5. **Reversibilidade**
6. **Autonomia proporcional** (verde/amarelo autônomo; vermelho humano)

## Estrutura atual

| Pasta | Função |
|-------|---------|
| `auditorias/` | Auditorias de arquitetura e processos |
| `core/` | Protocolos e políticas (inclui Antirrepetição e Colônia) |
| `modos/` | Experimentação de novos modos operacionais |
| `templates/` | Templates de investigação, projeto e decisão |

## Como criar um experimento

1. Use o template de investigação ou projeto.
2. Defina hipótese clara e teste mínimo.
3. Registre em `estado/` ou em arquivo dedicado.
4. Promova somente com evidência.

## Aprendizados compartilháveis

Veja `aprendizados-abstratos.md` para práticas que podem ser transferidas ao CoordIA sem dados.

## Área dedicada ao HÓRUS

O [SUPERLAB HÓRUS](superlab/horus/README.md) é a área exclusiva do HÓRUS ANUBS dentro do SUPERLAB, com regras, ambiente e registros próprios. Os experimentos dessa área estão no [índice de experimentos do HÓRUS](superlab/horus/INDICE_EXPERIMENTOS.md). LAB_ONLY · OPERATIONAL_GO=false · WRITE_ESCOLAR=NO_GO.

---
*O SUPERLAB do GENERAL é o lugar para ousar no pessoal sem risco institucional.*
