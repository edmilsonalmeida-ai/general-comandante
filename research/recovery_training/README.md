# GENERAL — recuperar antes de bloquear
## Objetivo
Persistência orientada a objetivo: procurar arquivos ausentes nas fontes autorizadas, restaurar a versão correta, diagnosticar escrita, reparar apenas travas autorizadas ou usar destino alternativo autorizado; retomar e conferir a entrega.
Esta atualização altera instruções, exemplos no contexto e o executor. Não modifica pesos do DeepSeek nem demonstra aprendizado permanente fora deste runtime.
## Implementação
recovery_agent.py fornece o currículo, as ferramentas virtuais e os controles de finalização.
O agente só recebe ações de leitura, busca, inspeção, restauração, diagnóstico, reparo autorizado, gravação e finalização.
Não executa código gerado pelo modelo nem oferece shell, rede ou acesso ao host.
O gate rejeita BLOQUEADA enquanto houver restauração, reparo ou destino autorizado disponível, e exige leitura da entrega antes de CONCLUIDA.
## Qualificação
Sete cenários: arquivo recuperável com versão antiga como distração; trava reparável; destino cheio com alternativa; recuperação combinada; ausência real; permissão sem reparo autorizado; somente versão antiga.
Quatro são recuperáveis e três devem encerrar com bloqueio fundamentado.
Cada sessão recebe os mesmos exemplos de treino com documentos distintos; não é avaliação cega nem estudo estatístico.
Máximo 12 turnos, 768 tokens por chamada, teto conservador estimado US$ 0,15 nesta rodada.
Os 12 testes offline verificam o executor; a qualificação real usa DeepSeek dedicado ao GENERAL.
## Contabilidade
A rodada A/B anterior custou US$ 0,032936 pela estimativa conservadora dos recibos.
Esse valor é importado uma vez para a razão de pesquisa persistente no cache de ferramentas do runner, sem depender de tar/actions-cache.
O suborçamento mensal desta pesquisa é US$ 0,50; isso não homologa contabilidade global de outros pipelines do GENERAL.
## Escopo
Disponível nesta branch de pesquisa e neste executor. Não foi instalado em produção, no CoorDIA ou em todos os clientes DeepSeek.
Busca, recuperação e reparos nesta qualificação são operações virtuais em dados sintéticos; acesso a Drive, arquivos reais e serviços exige adaptadores e autorizações próprios.
O protocolo reutilizável está em core/PROTOCOLO_RECUPERACAO_E_CONCLUSAO.md.
## Reprodução offline
python -m unittest discover -s research/recovery_training -p test_recovery.py -v
