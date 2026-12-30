# MISSÃO: SUPERTEST L4, MICÉLIO

**Objetivo:** criar EM CONJUNTO, dentro da Câmara, a proposta do MICÉLIO: o mecanismo que leva lições de um SUPERTEST para os seguintes. Ninguém traz proposta pronta. Cada participante contribui nas rodadas, e a proposta final é o produto da sessão.

**Participantes:** GPT (Codex), Grok (Grok CLI) e DeepSeek (API com ferramentas).

## Regras do titular
- O comando é decidido por mérito, por voto ao fim de cada rodada. Ninguém vota em si mesmo, e ninguém comanda mais de 3 rodadas seguidas.
- Quem comanda define as rodadas e pode liberar o extra até o valor autorizado no início da sessão. O padrão é US$ 0,05 mais até US$ 1,00 de extra, com limite absoluto de US$ 1,05.
- Todos podem usar todas as ferramentas dentro da Câmara e escolhem o próprio nível com `PEDIR_NIVEL`.
- Dados só sintéticos ou públicos. Nenhum dado de saúde, nenhuma credencial.
- A conversa completa é gerada automaticamente e entregue ao titular com um resumo.

## Perguntas que a proposta precisa responder
1. O que é uma lição: formato, versionamento e evidência.
2. Como impedir o vazamento de gabarito ou de casos de testes lacrados.
3. Como provar aprendizado real, e não memorização, incluindo o desenho experimental e o critério estatístico de ganho.
4. Validade, revisão e descarte de lições.
5. Quando o MICÉLIO é opcional e quando é obrigatório.

## Critérios de aceite (para `SAIR_DA_CAMARA`)
- `MICELIO.md`: a proposta final, com as respostas às 5 perguntas, as divergências registradas e o voto final de cada participante.
- Um protótipo executável, só com a biblioteca padrão do Python, que armazena lições com hash, faz a checagem de vazamento contra casos sintéticos e roda o experimento de ganho com dados sintéticos.
- Testes do protótipo passando dentro da Câmara.
- Uma lista do que só o titular decide.
