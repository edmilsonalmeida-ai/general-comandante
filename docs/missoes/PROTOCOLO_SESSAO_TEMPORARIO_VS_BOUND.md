# Protocolo de sessão: TEMPORARIO vs BOUND

## TEMPORARIO (padrão no ChatGPT)

- Quem: modelo na conversa, sem selo do host.
- Pode: rascunhar, planejar, escrever código, propor testes.
- Não pode: homologar aprendizagem da câmara, alegar plugin real, alterar inventory público para BOUND.
- Rotular saída: `[TEMPORARIO:<role>]`.

## BOUND (só host autenticado)

- Quem: agent_id no registry privado do host + runtime_binding + status BOUND.
- Pode: gravar mailbox/journal/broker, emitir recibo auditável, conversa bidirecional com peer BOUND.
- Continuação: reabrir store/Postgres e recuperar memória sem recriar identidade.

## Ponte ChatGPT → host

1. ChatGPT produz um pedido para o host autorizado. Assinatura e autenticação ocorrem no host usando credencial protegida, nunca colada no chat, issue, PR, logs ou manifesto público. O modelo não guarda segredo de BOUND.
2. Host valida identidade, sessão, manifesto, grants e escopo LAB, executa quando autorizado e devolve recibo (receipt_id, request_sha256, result_sha256).
3. ChatGPT anexa o recibo sanitizado e verificável ao relato; sem recibo, permanece TEMPORARIO.

## Encerrar rodada com temporários

Registrar na issue #35 ou no painel:

```
Rodada: <data>
Participantes: TEMPORARIO (lista de roles)
BOUND autenticados nesta rodada: (lista ou nenhum)
Recibos host: (links/hashes ou nenhum)
```
