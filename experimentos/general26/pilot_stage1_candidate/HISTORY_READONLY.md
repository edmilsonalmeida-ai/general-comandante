# E26 — inspeção somente leitura após STOP HISTORY_CONFIG

Âncora: tentativa T2 run 52107511221/job 161122627167 (main 536a6dcd534b0592dec7faa20c82ca53c114d7f9), STOP antes da admissão. Evidências #26 comentários 8124059993 e 8124154100. O histórico oficial anterior classificou o caminho como runner_cache_legacy; não é prova da configuração atual.

O novo probe mantém as proteções existentes. Verifica os predicados separadamente, classifica a hipótese cache somente lexicalmente, sem abrir dados fora do perfil, e observa presença/ausência do store piloto via handle nativo. Não lê ledger, credencial ou payload de provedor, não cria arquivo ou altera recurso, não efetua POST/GET DeepSeek. Baixa apenas fontes públicas GitHub pinadas para a execução isolada. Saída enum/booleanos sanitizados, run_id/source_sha, zero operações de provedor.

Não interpretar flags positivos como autoridade. config_stable=false invalida predicados de caminho; presença ou estado desconhecido exige conciliação. Ausência não autoriza reexecução, mudança de ACL, mudança do config ou gasto. O workflow exige main, tentativa 1, actor titular, environment lab e concorrência com o runner existente.

Validação offline: 10/10 fixtures incluindo falha transitória do escopo, mudança do config e classificação cache fora do perfil; 6/6 fontes verificadas; revisão independente. Só um novo read-only run protegido após CI verde e titular; jamais re-run T2. Nenhuma homologação global.
