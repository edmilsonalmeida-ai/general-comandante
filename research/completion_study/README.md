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

## Encerramento da rodada em 01/11/2026
Run final SUCCESS: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41341392484
SHA executado: 2fc64c54bf23c60c2a30e75ade4b2a5c90a17e63.
72/72 sessões, 279 chamadas, estimativa conservadora total US$ 0,032936.
A e B tiveram zero falsas conclusões e 18 artefatos corretos cada; um encerramento inválido em cada condição.
B usou 146 chamadas contra 133 de A, sem vantagem observada na amostra.
A primeira tentativa parou antes de qualquer chamada paga devido à conversão LF/CRLF do Windows; gravação de bytes corrigiu o problema.
O cache mensal não foi salvo corretamente (aviso de tar no Windows). Os recibos foram preservados nas trilhas do artefato, mas a razão mensal deve ser reconciliada antes de outra rodada paga.
O workflow agora é somente manual, com confirm_paid=false por padrão. Nenhuma nova rodada foi disparada depois da conclusão.
O resumo agregado está em results_20261101/summary.json. Nenhum saldo de conta, chave ou conteúdo pessoal foi incluído nesse resumo.
