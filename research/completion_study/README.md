# GENERAL: conclusão verificável de agentes — experimento exploratório
## Escopo
Dados inteiramente sintéticos; 3 tarefas-base e 4 variantes por tarefa (12 cenários).
72 sessões planejadas: A/B × 3 repetições por cenário. Apenas 3 tarefas-base:
não tratar as repetições como problemas independentes nem alegar generalização.
## Execução autorizada
Run: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41341279563
Código congelado da primeira execução: 719cdbcd63457684dfa6dcaa257467655ed3e7c5.
Nenhuma alteração em main ou no CoorDIA; modelo recebe somente arquivos virtuais sintéticos.
Máximo de 6 turnos por sessão, 768 tokens por chamada, deepseek-flash sem thinking.
Ordem embaralhada com semente 20261101; sessões independentes.
## Intervenção
A: executar e declarar estado em formato comum.
B: mesma instrução mais decomposição em requisitos, associação a provas e conferência final.
read/write/finish são ações JSON interpretadas por um controlador; nenhum código do modelo é executado.
O agente nunca recebe gabaritos, avaliador, credenciais ou caminho do host.
## Custos
Limite conservador estimado de US$ 0,75 para o experimento. Cliente GENERAL mantém teto
mensal de US$ 5 e teto de US$ 0,25 por chamada, sem retentativas automáticas.
Razão mensal em cache é de melhor esforço, conforme integração preexistente.
Reservar pior caso antes de cada chamada; se ocorrer erro, reter reserva e interromper.
A estimativa usa preços de pico consultados em 01/11/2026; faturamento depende do provedor.
## Evidência
pilot.py: 144 verificações offline, incluindo 84 sondas construídas de falsa conclusão.
test_live.py: 7 testes do controlador com modelo simulado; não são resultados A/B.
live_summary.json e live_records.json só são criados pelo experimento real.
Usar estado final de arquivos para avaliar; nunca aceitar a autodeclaração como prova.
Registrar falsas conclusões, sucesso real, sucesso não reconhecido, estados inválidos,
tempo, chamadas e custo. Separar variantes impossíveis e resultados por tarefa-base.
## Literatura
Advani (2026), arXiv:2606.09863: fenômeno de falsa conclusão já estudado; página
informa aceitação no workshop FAGEN/ICML2026. Não reivindicar descoberta do fenômeno.
Yao et al. (2024), arXiv:2406.12045: avaliação por estado final e consistência.
AgentBoard e AgentDojo: anais NeurIPS 2024, Datasets and Benchmarks.
Esta é busca inicial, não revisão sistemática nem reivindicação de novidade.
## Reproduzir offline
python research/completion_study/pilot.py
python -m unittest discover -s research/completion_study -p test_live.py -v
A execução paga usa apenas a credencial dedicada disponível no repositório GENERAL.
Não executar novamente o workflow para consultar resultados; ler o artefato do run.
