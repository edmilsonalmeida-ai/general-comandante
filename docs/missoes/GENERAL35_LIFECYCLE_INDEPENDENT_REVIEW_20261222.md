# GENERAL #35: reconciliação de sessão para revisão independente

Base: `1630e63d8ad07e37b3016bd43a85efef14142d49`. Somente código candidato inativo. **NO-GO para ativação.** Este branch não modifica o PR #43 nem migrações, não provisiona runtimes, não roda Neon e não autoriza produção.

O helper consulta recibos autenticados já obtidos pelo broker na mesma geração, após uma resposta perdida de open/close. O cliente deve persistir UUID, intenção e digest antes de enviar. Ausência significa desconhecido, não transação revertida. Não repetir a operação às cegas. Sem alteração de comportamento do broker.

Evidência local sem PostgreSQL: 15 testes offline originais e 5 testes do helper, compilados e executados em memória. Casos do helper: open e close com resultado perdido, ausência, recusas de inconsistência e duplicidade. O teste nativo original do PR #43 é separado e não valida este helper.

Gate ainda pendente para um ambiente descartável: provar open/close com resposta descartada após commit e reconciliação a partir de nova sessão; impedir rotação ordinária quando a geração anterior tem mensagens sem ACK, mantendo revogação emergencial independente e testando o caso concorrente; provar execução e recuperação pelos dois runtimes autorizados. Nenhuma dessas etapas foi homologada por esta revisão.

## Incremento de rotação ordinária no PR #43

O arquivo aditivo `sql/general35_rotation_guard.sql` é candidato inativo; não é uma migração aplicada ao Neon. O trigger exige owner com visibilidade integral (superuser ou BYPASSRLS), isolamento READ COMMITTED e geração crescente. O INSERT serializa contra dispatch e outras rotações; mensagens de gerações broker sem ACK impedem o avanço. Não altera o mecanismo de revogação emergencial por membro; em emergência, mensagens afetadas podem ficar indisponíveis e devem ser auditadas em vez de reemitidas ou apagadas automaticamente. A readmissão de um membro revogado é decisão administrativa distinta, nunca automática.

O teste nativo em PostgreSQL descartável reproduz um envio ainda não confirmado em transação, comprova a espera por lock de rotação concorrente e exige bloqueio após commit; verifica a mensagem na mesma geração, preserva revogação independente, confirma ACK e só então permite rotação, sem reinscrever o membro revogado. Também rejeita geração não crescente. O resultado de CI deverá ser verificado no head exato; este documento não declara sucesso antecipado. Não prova compatibilidade de privilégios do owner no Neon nem operação dos runtimes reais. **NO-GO para ativação** sem esses gates, auditoria independente e credencial segura.
