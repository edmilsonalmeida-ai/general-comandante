# HÓRUS ANUBS — auditoria focal sintética v0.2 (PE-01)

Consulta G0 documental: GENERAL #21. Não é execução do agente Micélio.
PR #1 e #2 fechadas sem merge; #2 head af6de6086070d446203323c143a33d2798a149b9.
Cofre v0.2 permanece alpha sintético; não usar material clínico/genômico real.

## Contraprova material

Fontes `sites-runtime/src/browser-vault.js` e
`v0.2-foundation/src/browser-vault.mjs` tinham mesmo blob Git
75b7763fef6ed2b91c39a0128b12dea02d1b038a. Com Node v24.24.0 / WebCrypto local,
cofre sintético em objeto de armazenamento falso, criação e um registro,
removi records sem atualizar tag, mantendo vault desbloqueado. addFixture
assina o índice corrompido; após lock/unlock, passa e contém somente o
substituto. Nenhum dado pessoal testado.

Correção focal: autenticar índice anterior e registros antes de mutar ou
rotacionar senha; recusar conteúdo alterado, não reassinar; limpar bytes
decifrados mesmo após erro de parse; não permitir payload sobrescrever ID
autenticado. Bloqueio por geração impede completar unlock/list/append
após lock; serialização recusa operações sobrepostas na mesma instância;
envelope de wrapping fixado exige novo unlock após rotação identificada
em outra instância. A comparação do snapshot antes do write recusa
mudanças já observadas, **não é CAS atômico entre abas**. Não há migração
do formato cifrado. Backup bloqueado pode ser exportado apenas como bytes
cifrados não autenticados naquela operação; restore/unlock verificam tags.

```sh
node --test v0.2-foundation/tests/browser-vault.test.mjs v0.2-foundation/tests/browser-vault-integrity-audit.test.mjs
```

18/18 PASS, 7 regressões + 11 novos, ambiente local com storage fixture.
Cópia baseline preservada. Sem publicação, conta real, Android real ou
alteração de dados.

## Ponte Windows — somente auditoria estática

Issue #15 ainda aberta; último recibo 6548994123: runner_ok=true,
python=true, py=true, zip_present=false, installed=false,
system_account=false, service_profile=false, real_data_transmitted=false.
Nada executado no host. Em main, script
`scripts/horus_windows_secure_install.py` blob
5477f46bfd62986691751281961b61c8ecc8f50d usa hash de ZIP fixo, ACL via
icacls, staging e comparação de arquivos existentes. O mesmo script
chama `horus_deepseek_real.py` com entrada rotulada clínica
pseudonimizada dentro de run_check, remove apenas duas variáveis de
ambiente e imprime api_calls=0 sem medição de rede/consumo. Não se pode
deduzir isolamento de rede, ausência de credenciais protegidas ou
inexistência de transferência. Não executar como diagnóstico.
Outros requisitos: verificar identidade Windows efetiva (não só env);
ACL sem permissões herdadas/ACE residuais; impedir reparse point/alias;
hash e extração do mesmo snapshot íntegro; proteção de originais e
catálogo fixo de código sintético; separar instalação/verificação offline
inteiramente de qualquer execução real. ZIP não aberto nem pesquisado.

## Gates ainda não comprovados

- Gateway Sites deve provar substituição de headers e teste de duas contas;
  `/api/session` confia em headers, documentação explícita de contrato
  ainda não verificado com acesso anônimo/owner de ponta a ponta nesta sessão.
- Consentimento persistente e revogação server-side, identidade real,
  controle de concorrência entre abas (Web Locks/CAS) e âncora externa
  anti-rollback. Um backup antigo integralmente válido pode ser restaurado
  como cópia em outro navegador; esta correção não estabelece frescor.
- Bloqueio não cancela uma escrita que já entrou no adapter de storage;
  não restaura a chave após lock, mas ciphertext pode ter sido persistido.
- Keystore, backup/recuperação real Android, exclusão/retensão, versões
  e auditoria independente. Rótulo synthetic não reconhece dados reais.
- Nenhuma homologação clínica, elegibilidade, diagnóstico, genômica,
  execução de fornecedor ou uso de dados reais.

Decisão: candidato LAB para auditoria independente; NO-GO para deploy,
dados reais e ponte Windows. Nenhuma publicação nem merge.
