# Candidate prospectivo E-LEGACY-HOLD (inativo)

Este contrato carrega a decisão contábil existente de #26 8157428729 para uma
futura admissão em custódia privada. Não é um ledger novo, motor de reserva,
autoridade de chamadas, reconciliação do legado ou substituição de T2/#146.

- Teto agregado: US$ 2; hold histórico conservador US$ 0,21. Os US$ 0,000957
  internos históricos estão abrangidos pelo hold, não adicionados novamente.
- Demais compromissos já verificados e independentes do hold diminuem o teto
  residual; reservas/resultado incerto são integralmente contados. Inventário
  incompleto congela a projeção; não há alteração/liberação de reserva.
- Conta institucional observada somente leitura em #26 8184100406. A vinculação
  individual da credencial histórica não está provada; não acessar, mover,
  alterar ou reutilizar os arquivos legados nem relaxar `HISTORY_CONFIG`.
- A política tem readback canônico e pins externos de identidade do store e
  inventário. Isso comprova conteúdo somente, não autentica os pins.
- A projeção de um eventual canário <= US$ 0,01 é só uma desigualdade necessária.
  Não prova limite real de tokens, tarifa vigente, saldo disponível, atribuição
  da credencial, custódia, nem reserva atômica. Nenhuma função envia/rastreia
  chamadas, libera hold ou retorna autorização de uso.

**Próximo gate único (requer autorização específica do titular):** preparar
separadamente a prova nativa **sem efeito financeiro** de um diretório novo e
fixo em perfil local NTFS verificado, reutilizando as primitivas já comprovadas
de `core/p2_windows_store35.py` e `pilot8_windows_store.py` sem alterar o
namespace T2 ou os ancestrais existentes. CREATE_NEW, DACL privada, FileID,
proteção de sidecar, transação e readback de um único registro de política
congelado; independentemente conferir a identidade e a cadeia. Não ler nenhuma
credencial ou arquivo legado nesse gate. Manter a eventual integração de uma
reserva de chamada única no motor #146 sob revisão de seu responsável; uma
credencial prospectiva exclusiva e vinculada à conta correta (não a histórica)
e autorização específica, tarifa/bound verificáveis e extrato de atribuição
são pré-requisitos ainda ausentes. Não executar T2 novamente.

Fixture offline: `python -B -m unittest discover -s tests -p test_e26_prospective_hold.py -v`.
Nenhum workflow nativo é criado por este candidato. LAB_ONLY, OPERATIONAL_GO=false,
WRITE_ESCOLAR=NO_GO, provider_calls=0.
