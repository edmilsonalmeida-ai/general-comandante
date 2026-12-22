# GENERAL #35: reconciliação de sessão para revisão independente

Base: `1630e63d8ad07e37b3016bd43a85efef14142d49`. Somente código candidato inativo. **NO-GO para ativação.** Este branch não modifica o PR #43 nem migrações, não provisiona runtimes, não roda Neon e não autoriza produção.

O helper consulta recibos autenticados já obtidos pelo broker na mesma geração, após uma resposta perdida de open/close. O cliente deve persistir UUID, intenção e digest antes de enviar. Ausência significa desconhecido, não transação revertida. Não repetir a operação às cegas. Sem alteração de comportamento do broker.

Evidência local sem PostgreSQL: 15 testes offline originais e 5 testes do helper, compilados e executados em memória. Casos do helper: open e close com resultado perdido, ausência, recusas de inconsistência e duplicidade. O teste nativo original do PR #43 é separado e não valida este helper.

Gate ainda pendente para um ambiente descartável: provar open/close com resposta descartada após commit e reconciliação a partir de nova sessão; impedir rotação ordinária quando a geração anterior tem mensagens sem ACK, mantendo revogação emergencial independente e testando o caso concorrente; provar execução e recuperação pelos dois runtimes autorizados. Nenhuma dessas etapas foi homologada por esta revisão.
