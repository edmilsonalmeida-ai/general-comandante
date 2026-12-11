# General P0 no Windows (somente LAB)

A tarefa usa o Agendador do Windows e inicia **no login do mesmo usuário**.
Não instala outro runner do GitHub, não abre porta, não modifica a política
do PowerShell, não pede senha/chave e não reinicia o PC. Usa o Codex com
login ChatGPT e o gateway DeepSeek do teste anterior, quando ativados e
aprovados localmente para um pedido sintético. Nenhum dado pessoal é aceito.

## 1. Conferência sem alterações nem gasto

A partir da raiz do pacote (pasta que contém `scripts` e `general_executor`):

    .\scripts\general-p0-windows.ps1 -Action Inspect

O esperado é `verified_l4: true`, usando o perfil local da rodada anterior.
Se for falso ou houver erro, pare e envie somente a mensagem de erro.

## 2. Instalação sem inferência

Na mesma conta Windows que executou o L4:

    .\scripts\general-p0-windows.ps1 -Action Install
    .\scripts\general-p0-windows.ps1 -Action BeforeRestart

Guarde os dois resultados. O primeiro registra uma tarefa limitada, sem
modelos; o segundo deixa um pedido pendente de aprovação no disco. Não
inicie outra cópia do runner do GitHub. Para desfazer a tarefa sem apagar
a fila, faça `-Action Uninstall`.

## 3. Teste de reinício

Quando puder fechar o que estiver aberto, reinicie normalmente e entre na
mesma conta. Não inicie manualmente o worker. Abra o pacote no PowerShell e
execute:

    .\scripts\general-p0-windows.ps1 -Action AfterRestart

Só `WINDOWS_REBOOT_LAB_PROBE_OK`, com dois horários de boot diferentes,
confirma o reinício, o início automático, a preservação do pedido e a leitura
do mesmo recibo num reenvio. O teste local gasta zero. Não é prova de que o
runner do GitHub volta sozinho.

## 4. Rodada sintética com modelos (separada)

Habilite o worker de modelos após o teste acima e submeta um único pedido:

    .\scripts\general-p0-windows.ps1 -Action EnableModels
    .\scripts\general-p0-windows.ps1 -Action SubmitModels

O operador local deve verificar e aprovar o digest mostrado:

    .\scripts\general-p0-windows.ps1 -Action ApproveModels -Digest <digest_exato>
    .\scripts\general-p0-windows.ps1 -Action Status

Este último teste pode gastar no DeepSeek e só roda dentro do saldo
conciliado do teto agregado de US$ 2. Usa o mesmo ledger, reserva por
turno, bloqueia tarifa vencida e nunca repete chamadas sem confirmação.
`NEEDS_RECONCILIATION` requer verificação do ledger, não novo pedido.
A saída pública da fila só devolve metadados sanitizados, não conteúdo,
IDs de sessão ou credenciais. Recibo de LAB não aprova produção.

O workflow manual da proposta recebe somente `submit` e `status`; para que
funcione, a mudança precisa da revisão normal na branch padrão, da mesma
conta do runner e de uma instalação previamente verificada no Windows.
Não altera nem contorna workflows manuais já protegidos.
