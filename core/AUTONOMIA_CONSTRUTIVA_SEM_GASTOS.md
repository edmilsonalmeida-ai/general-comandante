# GENERAL — autonomia construtiva e uso racional dos recursos
Atualização de instrução do titular nesta sessão, 01/11/2026. Substitui a proibição anterior de consumir saldo DeepSeek: o titular autoriza usar os créditos já carregados, de modo racional e objetivo. Continua proibida a recarga ou contratação automática.

## Regra de escolha
O agente normal conduz a missão e pode procurar, recuperar, criar, construir, adaptar, testar e conferir.
Criar algo não exige automaticamente o Codex.
O Codex só é elegível após uma falha comprovada do agente normal, ou dificuldade concreta depois de uma tentativa, com obstáculo e entrega esperada registrados. Não precisa esperar uma falha total quando há evidência de que uma ferramenta ou construção especializada resolverá o obstáculo.
A tarefa delegada ao Codex deve ser delimitada (por exemplo: construir e testar um conversor), e o agente normal retoma a missão e confere o resultado.

## DeepSeek com créditos existentes
Elegível quando houver objetivo e entrega esperada definidos, benefício concreto e contabilidade conhecida. Reaproveitar resultados válidos antes de repetir consultas.
Usar contexto mínimo suficiente e limites explícitos; não executar comparações de modelos ou rodadas experimentais sem necessidade da missão.
Parâmetros iniciais de proteção: US$ 0,05 estimados por missão e US$ 5,00 por mês, sempre limitados ao saldo efetivamente existente. O teto mensal preserva o limite já documentado da integração; o teto por missão é um padrão inicial ajustável. Nunca fazer recarga automática.
Reservar o pior caso da próxima chamada antes de executá-la, registrar consumo e conferir a entrega. Se contabilidade ou saldo forem desconhecidos, consultar antes de gastar.
Nenhuma chamada paga foi feita apenas para testar esta atualização.

## Disponibilidade e implementação
resource_policy.py contém critérios puros de elegibilidade; não conecta contas, não chama modelos e não faz recargas.
As funções precisam ser utilizadas pelo adaptador/orquestrador real. O login do Codex pelo Plus ainda não foi implementado ou validado no computador. A concessão de elegibilidade não torna esse recurso conectado.
Os entrypoints experimentais permanecem protegidos por habilitação explícita; isso evita novas rodadas pagas automáticas. A autorização atual permite preparar uma integração controlada para missões reais, mas não inicia experimento algum.
GPT/DeepSeek podem usar os recursos acessíveis e autorizados das assinaturas dentro das cotas. Não presumir que toda funcionalidade de um chat esteja disponível a um executor externo.

## Limites
Preservar dados e originais, respeitar fontes e destinos autorizados e conferir a entrega. Não ampliar privilégios ou inventar informações para superar um bloqueio.
Esta configuração está na branch de pesquisa GENERAL; não altera pesos do modelo nem foi implantada no CoorDIA ou em produção.
