# GENERAL-ENG-001 · Executor em laboratório

Protótipo isolado para a issue #26. O caso Ipê Azul é inteiramente fictício.
O executor encaminha cinco turnos alternados entre dois transportes e mantém
o contexto e o recibo de cada etapa. Não executa ferramentas escolhidas pelos
modelos, não aceita entrada pessoal e não encaminha a missão #25 automaticamente.
Ainda não comprova a autonomia geral da Colônia ou a homologação L4.

## Verificação sem gasto

    python -m unittest discover -s general_executor -v
    python -m general_executor --preflight

Os testes usam SQLite temporário e respostas artificiais. Não carregam chaves,
não chamam APIs e verificam as duas interfaces esperadas. Um recibo de fixture
é marcado como offline e nunca equivale a um recibo do provedor.

## Pré-condições para o Superteste pago

- Executor de confiança com as duas chaves de projeto em seu gerenciador de
  segredos; não expor no GitHub, nos logs ou no chat.
- Mesmo banco SQLite persistente para as duas missões e todos os processos
  que puderem consumir este teto. Usar um único host e disco local persistente
  (não sincronizar réplicas ou usar um banco novo por job).
- Conciliar gastos anteriores e reservas com os provedores antes de confirmar
  o banco canônico no host. O comando live nunca cria o banco.
- Fornecer OPENAI_API_KEY, DEEPSEEK_API_KEY, GENERAL_SHARED_LEDGER e, só após
  a conciliação, GENERAL_LEDGER_RECONCILED=1 nesse host. Rodar primeiro o
  preflight, que não testa autenticação nem faz chamadas externas.
- Consultar novamente os preços se a janela revisada até 16/12/2026 expirar.
  O teto agregado é US$ 2,00 e a estimativa conservadora, sem tarifa preferencial,
  é US$ 1,497269 para uma rodada nova. Essa estimativa não é um gasto realizado.
- Com saldo e configuração verificados, executar explicitamente
  python -m general_executor --live-synthetic no host do banco. Não agendar
  tentativas pagas automáticas nem executar esse comando no CI.

O custo registrado é um limite conservador calculado pelo consumo declarado,
não o valor final da fatura; portanto pode ser maior que a cobrança. Um timeout
ou resposta sem uso confiável mantém a reserva para conciliação, sem reenvio.
Recibos de uma rodada concluída são reutilizados sem nova cobrança. Revisar
conteúdo, uso e IDs dos cinco recibos antes de homologar. O pacote atual está
confinado ao caso sintético; a missão #25 continua separada e condicionada
à homologação.

## Conferência dos recibos sem repetir chamadas

Mantenha o JSON da execução real e o ledger no host autorizado. Antes
de aprovar, compare ambos em modo somente leitura:

    python -m general_executor.audit resultado.json --ledger "$GENERAL_SHARED_LEDGER"

O comando recalcula as entradas, confere a sequência e os IDs, compara
custos e saldos com o SQLite e rejeita saída marcada como simulada.
Ele não faz chamadas de rede e não comprova a origem de um ID. O veredito
estrutura/ledger não substitui a conferência de proveniência nos
provedores e a revisão do conteúdo da conversa. Caso haja divergência,
não repita chamadas sem conciliar a reserva.
