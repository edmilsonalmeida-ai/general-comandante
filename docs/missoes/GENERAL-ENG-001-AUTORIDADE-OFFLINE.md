# GENERAL #26 — autoridade de despacho: protótipo offline

O protótipo usa SQLite descartável em memória e não aceita caminho para banco
real. Separadamente, o teste de persistência usa SQLite em disco em diretório
temporário privado, com marca de fixture obrigatória. O auxiliar existe só nos
testes e rejeita arquivo sem essa marca ou com o nome do ledger canônico.

Os 92 testes do CI passaram no [commit af9d243](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51153155419/job/157978704415).
No ensaio, dois processos distintos disputaram a reserva; apenas um a obteve.
Após a saída normal dos processos, novos processos reabriram a mesma fixture,
preservaram a reserva incerta, o histórico, o teto e o consumo da cota local, e
recusaram reenvio. Isso não comprova retomada após falha abrupta, comunicação
entre máquinas, recuperação do ledger real ou entrega ao provedor.

Nenhum modelo foi chamado, nenhuma despesa ocorreu, nenhum caminho de execução
real foi habilitado e nenhum ledger real foi aberto. Não houve conciliação de
extrato nem liberação de gasto. A ferramenta somente de leitura da PR #42
permanece inalterada.

Execute `python -m unittest discover -s tests -p "test_lab_dispatch_*.py" -v`.
A autorização única vincula ID, principal já autenticado pelo chamador futuro,
hash dos bytes exatos, validade, modo, tarifa e limite. Reserva e marcação
pré-despacho ocorrem na mesma transação. Resultado incerto não libera a reserva,
não aceita reenvio e congela novos despachos pagos. A baixa precisa do principal,
permissão e recibo único. A prova retornada é interna ao fixture: não dá acesso
a nenhum provedor.

O Codex pelo login ChatGPT usa uma cota local em turnos, sem débito de API; isso
não é verificação da cota do ChatGPT nem do custo da assinatura. DeepSeek usa
o teto comum em micro-USD. OpenAI API não está habilitada. Não há fallback para
chave de API nem confirmação de saldo real. O ensaio não valida o fornecedor nem garante entrega exatamente uma vez.

Antes de ligar qualquer modelo: reconciliar extrato/recibos/pendências na conta
e janela corretas, validar tarifa vigente, escolher e provisionar um writer
autenticado para o ledger canônico (desativar antigos caminhos de escrita antes
do corte), e validar fronteira pré-envio, interrupção/retomada durável, recibos e
revisão independente. Não copiar o banco/credenciais nem operar SQLite e
PostgreSQL como escritores paralelos.
