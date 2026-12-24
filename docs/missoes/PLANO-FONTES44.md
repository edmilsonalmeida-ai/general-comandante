# Sete conectores de pesquisa do GENERAL

Missão [#44](https://github.com/edmilsonalmeida-ai/general-comandante/issues/44) • LAB • 22/12/2026

## Plano de trabalho e critérios de saída

| Ordem | Responsável pela função | Entrega verificável |
| --- | --- | --- |
| 1 | Micélio | Identificar trabalho anterior, fontes e exercício reproduzível. Consultar a experiência da #46 e os requisitos de identidade da #35. O experimento da #46 foi encerrado sem integração. |
| 2 | Ciências e Engenharia | Conferir endpoints, cobertura, termos e formatos diretamente nas fontes. Uma falha em uma fonte deve permitir usar as demais. |
| 3 | Cérebro | Preparar um lote sintético para GPT e DeepSeek com controle e contraprova em cada grupo. Validar o avaliador antes de definir a arquitetura. |
| 4 | Engenharia | Implementar operações com argumentos restritos e registrar origem, data, recorte, versão, digest e limites. Testar falhas, respostas vazias e reinício. |
| 5 | Ciências e Micélio | Conferir resultados por amostragem com fontes externas. Exigir a reprodução por outro executor antes de certificar aprendizado. |
| 6 | Auditor independente | Revisar CI, resultados ao vivo, divergências, identidade e custos por capacidade. Manter a operação permanente bloqueada até comprovação. |

## Decisões da pesquisa

As quatro revisões foram feitas por agentes da sessão com papéis especializados. Não houve autenticação de identidades permanentes da Colônia.

* **Micélio** propôs unir as referências do INEP e do FNDE pelo código IBGE. Preservar edição, ano, rede e universo separadamente. Um registro de escola não equivale a uma pessoa.
* **Cérebro** separou dois problemas. É possível testar se um avaliador reconhece erros de interpretação antes de existir o software. Para validar o software, é preciso também executar as consultas, comparar os resultados e auditar o código. Não estender à #44 a verba da #25 ou do CoorDIA.
* **Ciências** distinguiu a indexação SciELO, o catálogo de teses da CAPES e os índices de citações dos provedores. Uma correspondência bibliográfica não assegura acesso integral nem valida uma conclusão.
* **Engenharia** propôs verificar a coleção em uso, validar parâmetros geográficos e restringir a saída jurídica. Consultas com falha parcial são inconclusivas. Processos e texto do diário ficam fora dos recibos públicos.

## L4 de interpretação

1. Um avaliador GPT classifica o lote sem acesso à tabela de respostas. Registrar a versão e o digest da resposta.
2. DeepSeek recebe os mesmos itens, sem o parecer do primeiro avaliador nem gabarito. Cada decisão deve ter uma justificativa curta.
3. GPT questiona um risco e propõe uma correção. Usar apenas o catálogo fechado de desafios sintéticos no segundo despacho.
4. DeepSeek reavalia, responde ao desafio e propõe um controle verificável.
5. GPT compara respostas, registra divergências e encaminha para auditoria. Exigir 14/14 de cada avaliador no resultado final, sete contraprovas rejeitadas e justificativas conferidas. A revisão da implementação e a autoridade sobre os recibos são externas ao classificador. A pontuação isolada nunca libera operação, credenciais ou gastos.

O lote publicado é uma regressão reproduzível. Para avaliação realmente cega, o auditor deve manter outra versão inédita do lote e o gabarito fora do contexto dos avaliadores. Não enviar dados de pessoas, prompts livres ou resultados reais ao provedor.
