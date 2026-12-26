# Primeira conversa autenticada no GENERAL LAB

O fluxo manual `general35-sessions-lab.yml` usa o par existente na geração 1 e a credencial restrita de host do ambiente lab. É exclusivo do Windows identificado como GENERAL-LAB-WINDOWS e da main. Aprovar no GitHub apenas a versão conferida, depois dos testes. Não executar em paralelo com o operador local. Nenhuma das duas chaves privadas entra no broker, e o WSL e os trabalhadores recebem ambientes sem credenciais. As contas do par são distintas no mesmo computador. Quem administra o computador continua sendo uma autoridade comum.

O lançador extrai somente arquivos públicos da revisão, verifica seu resumo e usa o ambiente Python já preparado. O Windows usa o endpoint direto fixado e a conexão TLS com verificação integral, canal vinculado e conta general35_host. O bloqueio de sessão do PostgreSQL serializa a tentativa. O fluxo confere o selo do banco, os vínculos do registro privado e o estado inicial. Atividade já gravada interrompe a primeira conversa. Não reinstala, não matricula, não usa credencial de proprietário e não concede permissões.

1. GENERAL prepara os 14 casos localmente e envia a referência ao lote de evidências.
2. Micélio confere o lote, faz seu próprio preparo, responde e confirma o recebimento.
3. GENERAL abre uma nova sessão, recupera a memória e confirma a resposta.
4. Micélio e GENERAL voltam em processos novos. Cada um confere a memória e as duas confirmações.

Aceite exige cinco sessões distintas encerradas, quatro gravações de memória, duas mensagens relacionadas, dois ACK e 33 recibos únicos sem repetição. A prova de recuperação é a conferência dos dados efetivamente relidos pelos trabalhadores e pelo host. O resumo da lista ordenada de identificadores dos recibos permite comparar o relatório ao banco sem expor identificadores. A memória nesta etapa contém referências. O teste de consultas públicas e a validação de aprendizagem são separados. Não há acesso a modelos externos.

Em caso de parada, conferir os totais, a geração e as sessões abertas no LAB antes de prosseguir. Qualquer recibo ou sessão parcial exige conciliação. Não repetir a primeira conversa ou alterar o estado para contornar uma recusa. A execução de teste usa um cluster temporário sem acesso à rede. A prova do LAB exige o registro do fluxo aprovado e a leitura independente no Neon.

## Retomada do run 51965018129

O run inicial parou após confirmar a leitura de memória do GENERAL na terceira sessão. O fluxo ativo agora aceita somente a sequência autenticada de 19 recibos desse incidente, com os dois primeiros processos encerrados, um ACK e quatro memórias intactas. O resumo do prefixo foi conferido fora do executor. A causa da parada não foi determinada pelo log sanitizado. A recepção privada aguarda no máximo a curta antecipação de um relógio antes da verificação normal. A validade das assinaturas permanece inalterada.

A recuperação usa o mesmo GENERAL para assinar a leitura de recibos e o encerramento da sessão em aberto. Só depois da conciliação do recibo de abertura, a assinatura de encerramento é admitida. Novos processos usam o fluxo original com lista reduzida de ações e ferramentas desabilitadas. O único efeito de negócio pendente é a confirmação da resposta de Micélio. O resultado previsto é PAIR35_RECOVERED com seis sessões encerradas, 37 recibos incluindo os 19 originais, dois ACK, quatro entradas de memória conferidas e nenhum novo preparo. Se houver qualquer divergência ou novo incidente, interromper e conciliar. Nunca restaurar o script antigo nem alterar as tabelas para forçar a retomada.
