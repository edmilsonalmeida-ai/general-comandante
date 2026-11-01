# ATUALIZAÇÃO — login ChatGPT confirmado
Em 01/11/2026 às 16:32 (America/Cuiaba), o executor Windows confirmou auth_mode=chatgpt e codex_ready=true após o login do titular. Codex CLI 0.166.0; gateway instalado; credencial DeepSeek configurada; 43 testes offline aprovados; zero chamadas de inferência nesta verificação. O gateway revalida o login a cada acionamento. A primeira inferência real e a disponibilidade de cota não foram testadas.
Prova: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41347383378
SHA: 715f6788395ab524184c68e9ec867afdd87e58d6.
As seções abaixo preservam o registro anterior à conclusão do login; a pendência de autenticação está resolvida.

# GENERAL — ativação dos recursos no Windows
Data: 01/11/2026. Run: https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/41346128258
SHA implantado: d7b97d80f609d148ce99ef1a05e8bb6e6111935b.

## Estado comprovado
- Codex CLI oficial 0.166.0 instalado em pasta própria do GENERAL.
- Login ChatGPT ainda necessário; não declarar Codex/Plus operacional.
- resource_gateway.py instalado no Windows; 43 testes offline aprovados também no runner.
- Credencial dedicada DeepSeek configurada com DPAPI, protegida pela conta Windows; nenhum segredo foi gravado no GitHub ou em artefatos.
- Zero chamadas de inferência nesta ativação; nenhum crédito de API consumido.
- Não houve merge em main nem alteração no CoorDIA.

## Única etapa humana para o login
No Windows, Win+R:
%LOCALAPPDATA%\GENERAL\ATIVAR_CODEX_PLUS.cmd
Entrar na conta do ChatGPT Plus. O atalho usa login oficial, restringe autenticação a ChatGPT, não solicita chave API e atualiza resources.json depois do login.
Nunca enviar senha, token ou auth.json ao assistente, GitHub ou relatório.

## Uso pelo agente normal
O componente instalado está em %LOCALAPPDATA%\GENERAL\resource_gateway.py.
Recebe arquivo JSON privado de missão. Sem --execute, apenas decide o recurso; não chama modelos.
Com --execute, aplica os controles e aciona o recurso elegível. Esse componente não é um serviço autônomo permanente nem conecta todos os recursos das assinaturas.

Campos obrigatórios da missão: domain=GENERAL, objective, expected_delivery, mission_id para executar. resource pode ser auto, codex ou deepseek.
Codex exige falha com evidência, ou tentativa do agente normal com dificuldade e entrega específicas; no modo auto, task_type code/build/repair escolhe Codex quando elegível.
DeepSeek exige deepseek_benefit, saldo e razão conhecidos, estima e reserva custo antes da chamada, usa modelo econômico e limita saída. Padrões: US$0,05 por missão, US$5/mês, 16 chamadas no máximo por missão, sem recarga automática. Reutiliza resposta anterior para pedido idêntico; chamadas de resultado incerto retêm reserva e exigem reconciliação.
Codex usa conta ChatGPT, ambiente sem chaves de API, workspace isolado da missão e nenhum fallback automático para API. Resultado de processo não equivale a entrega aprovada: o agente normal deve conferir o artefato.
Somente os recursos efetivamente conectados podem ser acionados. O cliente DeepSeek já havia sido verificado em rodadas anteriores; não houve nova chamada paga para testar a credencial durante esta ativação.

## Limite da comprovação
A instalação e os controles foram testados; não houve nova inferência Codex nem DeepSeek. O primeiro acionamento real precisa conferir autenticação, disponibilidade de cota e entrega. Os 43 testes e o provisionamento não comprovam acesso a todos os recursos do Plus ou do chat DeepSeek.
