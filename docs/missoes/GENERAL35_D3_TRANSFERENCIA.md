# GENERAL LAB · #35 · D3 · Aplicação individual

**Situação** — A avaliação individual permanece desativada. O único fluxo nativo desta etapa é o inventário manual de recursos, aprovado pelo titular em 27/12/2026. A análise não autoriza mudança operacional, chamada a provedor, plugin, acesso escolar ou homologação.

## O que a avaliação mede

A [D2 concluída](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52085302400/job/161051285908) documentou a recuperação da lição e uma nova aplicação da mesma subtração. Os nove integrantes já tiveram contato com o conteúdo. A primeira fase da D3 mede o desempenho sem nova consulta. A segunda mede a aplicação com consulta à própria memória. Mudanças podem refletir prática, redação, aleatoriedade ou acesso imediato ao texto.

A avaliação usa o registro histórico do Censo incorporado à lição. A tarefa é avaliar afirmações sobre período, território, unidade e variável, justificar os limites da fonte e dimensionar uma capacidade hipotética. As questões têm redações diferentes e a mesma polaridade por conceito em cada par. A posição das afirmações varia. A pontuação segue o conceito. A operação matemática exige o mínimo de unidades inteiras e o déficit se fosse usada uma unidade a menos.

O teste de regressão reproduz o risco apontado na [revisão do instrumento](https://github.com/edmilsonalmeida-ai/general-comandante/issues/35#issuecomment-8117747872). No conjunto analítico anterior, 15.438 de 89.473 pares trocavam o acerto de uma regra inadequada de arredondamento para dezenas. Nos 74.035 pares que passam pelo novo filtro, tanto a regra da unidade mais próxima quanto a da dezena mais próxima mudam de acerto zero vezes. Isso controla dois atalhos. A equivalência linguística continua sujeita à revisão.

## Ordem e custódia previstas

1. O host protegido deve manter a mesma conexão e a trava exclusiva. Conferir a cadeia D1/D2, as duas operações preservadas, as 34 concluídas, os dados legados por escopo e os dois identificadores do arquivo obtidos na [verificação de 27/12](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/52102412847/job/161106219510). A verificação histórica não concede autorização. Não repetir o despacho anterior.
2. O avaliador privado sorteia os pares e registra o compromisso com sal aleatório, os identificadores reservados, a lista autenticada de chaves e as referências do motor, modelo e parâmetros. Manter a rubrica e o diário fora do ambiente dos executores. O modelo deve receber exclusivamente os bytes da tarefa correspondente.
3. Recolher as nove primeiras respostas em sessões distintas e fechá-las antes de qualquer nova consulta. Em outras nove sessões, exigir a leitura autenticada do próprio registro e a origem exata da lição. Só a projeção pedagógica acompanha a nova pergunta. Proibir feedback, respostas anteriores e comunicação entre processos.
4. O monitor deve observar a entrada e a saída diretamente no processo isolado. Associar a captura à identidade, à instância, à sessão, ao desafio e ao ambiente de inferência. Guardar a saída antes de conferir a assinatura. Uma assinatura sobre texto recebido de terceiros não demonstra autoria.
5. Conferir independentemente o estado do banco. O único acréscimo previsto é de 18 sessões fechadas e 45 recibos, com 18 aberturas, nove leituras e 18 encerramentos. Exigir igualdade do histórico restante. Só então selar a abertura do compromisso no diário privado. Perda de trava, resposta incerta ou divergência interrompe o lote. Preservar evidências para conciliação, sem repetir automaticamente.
6. A revisão recebe tarefas e respostas em ordem aleatória, com identificadores cegos e resumos do lote e dos dois conteúdos. Respostas podem conter pistas na prosa. Um revisor independente deve verificar a eficácia do cegamento e possíveis conflitos antes de julgar.

## Decisão individual

Dois avaliadores independentes devem registrar separadamente se o texto explica as limitações da fonte e se demonstra a necessidade e a suficiência da capacidade, incluindo o arredondamento e o déficit. Divergência, parecer ausente ou resposta inválida bloqueia o resultado do lote. O acerto numérico exige valores corretos e justificativa matemática aceita. A análise preserva quatro decisões por conceito, a justificativa conceitual e o cálculo.

| Observação | Interpretação permitida |
| --- | --- |
| Perda em qualquer indicador | Regressão ou resultado misto |
| Interpretação ou justificativa incompleta | Transferência conceitual insuficiente |
| Apenas a parte matemática permanece incompleta | Cálculo insuficiente |
| Desempenho integral nas duas fases | Domínio anterior observado |
| Apenas o cálculo melhora até o acerto integral | Melhora aritmética |
| Melhora conceitual até o acerto integral após a consulta | Indício de aplicação assistida que exige contraprova |

Publicar, após revisão, apenas totais dos oito destinatários. Relatar Micélio separadamente como emissor. Os controles cobrem todas as 4.096 transições binárias. Nenhuma delas comprova por si só aprendizagem coletiva ou mudança nos pesos do modelo.

**Contraprova futura.** Um avaliador externo ao gerador deve elaborar um problema novo, sem reutilizar os enunciados, com outra forma de decisão sobre uma inferência histórica e uma condição que mude a resposta correta. Registrar critérios e compromisso em privado antes da exposição. Obter resposta individual em sessão nova, sem solução, feedback ou nova consulta, após intervalo pré-definido. Comparar as justificativas independentemente, documentar perdas, domínio prévio e possíveis pistas. Qualquer conclusão exige avaliação das alternativas causais e evidências próprias. Esta proposta não executa essa etapa.

## Limites técnicos e reprodução

- O arquivo `.github/workflows/general35-p2-d3-resources-lab.yml` reproduz o exemplo revisado em `experimentos/general35/d3_transfer_candidate/`. O disparo exige o titular, a branch principal e a aprovação do ambiente LAB. Não há entradas livres, checkout ou segredos. O trecho Linux mede arquitetura, CPU, carga, memória, limite visível do grupo de controle, espaço e presença em caminhos fixos. Uma ausência nesses caminhos é inconclusiva. O valor -1 indica limite indisponível ou não definido. A inspeção pode iniciar a distribuição WSL. Não instala nem executa o motor ou o modelo.
- Para execução real ainda são necessários inventário autorizado, validação do ambiente de inferência sem rede, processo de monitoramento protegido, vínculo dos signatários, diário durável com exclusão entre reinícios, adaptadores nativos de sessão e revisão autenticada independente. Os objetos injetados pelos testes são descartáveis. As chaves, conteúdos, registros e gabaritos de um eventual lote ficam privados.
- A autorização desta integração cobre uma inspeção manual de recursos. O retorno esperado é `D3_RESOURCES_ONLY`. Um resultado ausente ou inconclusivo exige análise antes de nova ação. O inventário não libera sessões D3. O item 7 segue em separado.

Na raiz do repositório, execute apenas a suíte isolada com o comando abaixo.

```sh
python3 -B -m unittest discover -s tests -p 'test_p2_d3_*.py' -v
```
