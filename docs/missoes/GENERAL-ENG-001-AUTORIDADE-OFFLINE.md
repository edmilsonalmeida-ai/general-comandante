# GENERAL #26 — autoridade de despacho: protótipo offline

O teste usa exclusivamente um SQLite descartável em memória. Não aceita caminho
para banco real, não chama modelos, não instala worker e não fornece endpoint.
Todas as autorizações, tarifas, débitos e respostas do teste são fixtures. Não
houve conciliação do extrato nem liberação de gasto. A comparação em leitura da
PR #42 permanece inalterada.

Execute `python -m unittest discover -s tests -p test_lab_dispatch_authority.py -v`.
A autorização única vincula ID, principal já autenticado pelo chamador futuro,
hash dos bytes exatos, validade, modo, tarifa e limite. Reserva e marcação
pré-despacho ocorrem na mesma transação. Resultado incerto não libera a reserva,
não aceita reenvio e congela novos despachos pagos. A baixa precisa do principal,
permissão e recibo único. A prova retornada é interna ao fixture: não dá acesso
a nenhum provedor.

O Codex pelo login ChatGPT usa uma cota local em turnos, sem débito de API; isso
não é verificação da cota do ChatGPT nem do custo da assinatura. DeepSeek usa
o teto comum em micro-USD. OpenAI API não está habilitada. Não há fallback para
chave de API nem confirmação de saldo real. O protótipo não demonstra recuperação
após o processo, validação do fornecedor ou entrega exatamente uma vez.

Antes de ligar qualquer modelo: reconciliar extrato/recibos/pendências na conta
e janela corretas, validar tarifa vigente, escolher e provisionar um writer
autenticado para o ledger canônico (desativar antigos caminhos de escrita antes
do corte), e validar fronteira pré-envio, interrupção/retomada durável, recibos e
revisão independente. Não copiar o banco/credenciais nem operar SQLite e
PostgreSQL como escritores paralelos.
