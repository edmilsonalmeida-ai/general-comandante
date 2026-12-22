# GENERAL-ENG-001: conferência financeira somente leitura

Esta ferramenta não migra o ledger, não grava ajustes, não chama modelos e não
libera execução paga. O arquivo SQLite deve ser o ledger canônico no host
autorizado, com as tabelas config e calls do GENERAL. Não criar um arquivo vazio
para suprir falta de acesso; o programa abre somente um banco já existente.

No ambiente privado, formar dois arquivos JSONL normalizados: inventário legado
de recibos, e extrato de débitos do provedor para a mesma conta e janela. Cada
linha deve conter somente provider, provider_id e cost_micro_usd (inteiro em
milionésimos de dólar). Se o provedor oferecer somente valores agregados ou
estimativas, documentar a lacuna: não fabricar IDs ou preços por chamada.
Preservar o extrato original e os estados legados incertos no ambiente privado;
esta ferramenta não certifica a completude da coleta nem libera essas reservas.

    python -m general_executor.finance_reconcile --ledger caminho/ledger.db --legacy caminho/legado.jsonl --provider caminho/extrato.jsonl

O relatório imprime somente contagens e valores agregados. Recibos repetidos
dentro de uma fonte, montantes divergentes, recibos sem contraparte e reservas
abertas impedem a afirmação de correspondência. Um mesmo recibo nas três
fontes não é uma nova cobrança. O preço estimado por tokens não é uma fatura:
qualquer diferença precisa ser explicada e verificada fora da ferramenta.

Antes de qualquer chamada paga: conferir conta, intervalo e completude,
reconciliar também reservas legadas, verificar tarifa/limite atuais, garantir
um único escritor autorizado e reserva atômica no ledger efetivamente usado.
O resultado desta ferramenta não define saldo disponível nem substitui esses
controles. Não manter cópias do SQLite/extratos no GitHub.
