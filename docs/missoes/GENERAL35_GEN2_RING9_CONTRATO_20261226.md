# GENERAL #35 — Contrato GEN2 RING9 (LAB, inativo)

**Escopo:** passos operacionais necessários à missão #35, sem criar identidade, alterar a geração, emitir credencial, ampliar privilégio, mudar workflow ou consultar fornecedor. Este código não lança executores. `OPERATIONAL_GO=false`.

## Sequência e aceite técnico

Ordem fixa dos nove papéis. Cada sessão usa UUID inédito, encerra e ocorre em três fases sequenciais:

1. Abre sessão, verifica ausência da nova memória, escreve a própria referência, envia pergunta ao sucessor, fecha.
2. Abre nova sessão, recupera o mesmo ref/version, lê mensagens esperadas, confirma a pergunta recebida, responde explicitamente ao predecessor com `reply_to` correlacionado, relê e fecha.
3. Abre terceira sessão, relê a memória, confirma a resposta recebida e relê o diálogo, fecha.

Aceite: **27 sessões encerradas, 162 recibos não repetidos, 9 perguntas + 9 respostas (18 mensagens), 18 ACKs, 9 memórias, 77 recibos históricos preservados**. O protocolo e readback verificam identidade/papel, geração e selo, IDs, digest e ações exatas, isolamento de participantes e as relações pergunta/resposta/ACK. Receipts and readback are distinct. Nenhuma repetição após perda de resposta: conciliar exclusivamente por leitura.

## Entradas e limites

- `core.ring9_actor_session.serve`: o runtime protegido fornece ring, papel, fase, sessão e interface de assinatura já autenticada em âmbito local; comando recebido não pode substituir os parâmetros. Não abre arquivo de chave nem executa processo.
- `core.ring9_host_session.coordinate`: usa a conexão host restrita já autenticada, com o advisory lock existente mantido durante todo o ciclo; fornece a execução ao broker e readback de escopos por papéis. A fábrica de canais é responsabilidade do operador confiável e deve vincular cada processo independente ao papel existente, com deadline e sem acesso cruzado.
- `core.ring9_host_readback.HostReadback`: transações REPEATABLE READ / READ ONLY, verificação de papel, epoch e membros, digest fixo dos 77 recibos reais previamente auditados e histórico de dados pré/pós. A leitura própria por papel não amplia privilégios. Pin de teste é diferente e só fornecido no PostgreSQL descartável.

**Não é um adaptador de lançamento do Windows/WSL.** O host deve usar o procedimento protegido existente e uma extensão local revisada que exponha a entrada de sessão dos sete executores atuais. Não reaproveitar o workflow GEN1 nem executar os scripts de matrícula/rotação. Não publicar credenciais, chaves ou conteúdo privado. A trava é cooperativa, não impede outra conexão não cooperativa: confirmar exclusividade e reconciliação antes da única rodada. Exigir prova do ambiente/identidade independente do comando do peer, canais distintos e deadlines. A aprovação do protocolo fixture não autoriza por si só implantação ou execução live.

## Provas

CI padrão pública existente, sem novos gatilhos. Testes locais autenticam assinaturas de **identidades sintéticas**; integração native usa PostgreSQL descartável e conexão host restrita, com contraprova de readback independente na fixture. Não são sessões dos nove atores matriculados. Sessão, diálogo técnico e recuperação não demonstram aprendizado semântico, prática independente de plugins, conciliação de fatura ou L4 global. Os sete foram matriculados com capability `broker35`; outros acessos requerem concessão mínima formal e verificação distinta, não contornar o contrato atual.
