# Arquitetura HÓRUS ANUBS

## Camadas
- HÓRUS.TIMELINE — estrutura longitudinal e rastreabilidade.
- HÓRUS.HOST — genoma humano, farmacogenômica e variantes do hospedeiro.
- HÓRUS.TRIALS — registros oficiais, critérios e contatos de estudos.
- HÓRUS.EVIDENCE — literatura, protocolos e evidências.
- HÓRUS.NGS — bridge futuro para análise local de FASTQ/BAM/CRAM/VCF.

Expansão planejada: HÓRUS.VIRUS, HÓRUS.RESERVOIR, HÓRUS.IMMUNE, HÓRUS.CURE-MATCH e HÓRUS.RESEARCH-BRIDGE.

## Fronteiras científicas
Genoma humano, HIV viral/proviral, reservatório e sistema imune são domínios separados. Nenhum resultado de uma camada deve ser promovido a conclusão de outra sem método e evidência apropriados.

## Fluxo de evidência
fonte bruta → resultado original → derivado reproduzível → interpretação → hipótese.

## Ponte clínico-científica privada (tópico dedicado)

A especificação `HORUS_PONTE_CLINICO_CIENTIFICA.md` organiza a ligação futura entre **fontes públicas de pesquisa** e o **histórico individual mantido em cofre privado**, sob regras de isolamento estrito. Esse tópico corresponde à expansão prevista `HÓRUS.CURE-MATCH / HÓRUS.RESEARCH-BRIDGE`, mas **não ativa dados reais**, não altera o runtime HÓRUS v0.1 (SANDBOX_ONLY) e não é um endpoint público. A autorização, o armazenamento privado e os testes de segurança devem ser homologados antes de qualquer cruzamento individual.
