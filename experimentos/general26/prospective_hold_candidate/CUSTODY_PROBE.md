# Prova prospectiva de custódia de um registro (candidato inativo)

Esta etapa não instala ledger nem motor de reserva, não acessa DeepSeek, Neon,
credenciais, arquivos históricos, a área T2 ou dados de outro domínio. A política
de #179 continua intacta e o inventário financeiro continua **desconhecido**.
O digest UNKNOWN_INVENTORY é um compromisso explícito de ausência de inventário,
nunca um pin de um inventário completo. O limite residual projetado é zero.

Código candidato, fixtures SQLite offline e workflow.yml.example inativo, fora de
.github/workflows; nenhum workflow ativo ou execução.
Para uma futura prova local, titular e revisor devem autorizar separadamente
um único workflow protegido, commit/pacote fixado, usuário Windows LAB, ambiente
sem segredos e sem outros jobs. O launcher futuro deve construir o conjunto exato
de nomes `SYSTEMROOT,WINDIR,SYSTEMDRIVE,LOCALAPPDATA,USERPROFILE,TEMP,TMP,USERNAME,COMPUTERNAME,PATH`.
Qualquer nome extra, incluindo GENERAL_LAB_*, PG*, NEON*, TOKEN, API_KEY ou
credenciais de outros provedores, é recusado antes das primitivas nativas.
Nenhum conteúdo de variável de credencial é lido. Não chamar as funções privadas pelo terminal
nem interpretar o código como autorização.

## Escopo de uma futura prova

- Novo sibling fixo `%LOCALAPPDATA%/GENERAL-E26-PROSPECTIVE-POLICY-V1/policy.sqlite3`,
  sem acesso a descendants históricos. Validação de perfil/ancestrais NTFS em leitura,
  proteção por handles, FileID e token. CREATE_NEW, DACL privada apenas nos objetos
  recém-criados. Antes de qualquer leitura do novo arquivo, recusar reparse, hardlink,
  troca de FileID, ACL incompatível ou arquivos inesperados. Não reparar ACL de raiz.
- Uma transação SQLite DELETE/FULL, sidecar real com identidade e ACL verificados.
  Um registro congelado da política: hold US$0,21 e teto US$2, inventário desconhecido,
  valor de projeção zero, reconciliação/custódia financeira/live sempre false.
- Reabrir somente leitura e conferir schema, uma linha, canonical pin, FileID e ACL.
  O recibo prospectivo atesta custódia **do registro de prova**, não custódia de ledger
  financeiro nem autorização. Exigir releitura independente RO com os dois digests
  externos após o primeiro run autorizado; a reabertura independente mantém handle
  sem compartilhamento de escrita/deleção durante a leitura. A primeira transação
  requer compartilhamento de escrita e a prova não exclui teoricamente interferência
  por processo com o mesmo proprietário/admin fora do modelo de checks de identidade.
  Não tomar esses valores como prova de
  um ledger histórico, saldo, preço ou inventário. Sem auto follow-on.
- STOP em qualquer incompatibilidade, sem retry, sem apagar a pasta, nem recuperar,
  reabrir para escrita ou editar ACL. Uma pasta existente recusa criação, ainda que vazia.
  Se COMMIT retornou erro ou a leitura pós-COMMIT falhou, o objeto pode estar
  completo: preservar tudo, não criar de novo e não alegar sucesso com resultado
  incerto. Reconciliação posterior somente leitura sob autorização delimitada.

## Testes e limites

`python -B -m unittest discover -s tests -p test_e26_prospective_custody_probe.py -v`

Fixtures: SQLite real em pasta temporária, identidade por inode e fake Store;
contraprovas de existentes, extras, sidecars, mudança do arquivo/schema/policy,
digests externos errados, interrupção pré-commit, perda do retorno do COMMIT,
perda da releitura pós-COMMIT, preservação do registro e recusa de replay. Teste
recusa marcador nativo em FakeStore mesmo se o predicado de plataforma for mockado.
Não executa Win32, não comprova DACL real, integridade do host nem recuperação
pós-commit. A cadeia NTFS real usa as primitivas previamente existentes
`core/p2_windows_store35.py` sem chamar seus métodos de storage legado.

O template fixa exatamente cinco arquivos do codeload público, sem checkout,
credenciais, providers ou DB remota; ambiente lab protegido e run manual único
por titular/runner/host/main/attempt1. Confere hash de pacote e de cada arquivo,
cria temporário só para código e entrega ambiente filho exato sem segredos.
Valida exclusivamente marcador sanitizado; falha/timeout gera STOP sem retry.
A releitura independente posterior é separadamente autorizada, não outro run automático.

LAB_ONLY, OPERATIONAL_GO=false, WRITE_ESCOLAR=NO_GO, paid_usd=0.
