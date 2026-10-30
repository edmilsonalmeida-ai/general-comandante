# Consolidação das PRs #9 e #10 — GENERAL
Protocolo GENERAL-ACADEMICO-CE-20261030-001. Data: 30/10/2026.

## Origem e preservação
Base original #7 preservada. A candidata parte do commit 9b5b82ad2e2ca29a054ca07c2712f54e63e7a163 da PR #9. Incorpora os registros históricos da PR #10 em 65b41dc63ff495f413b2ba6f553fa15181292d45, explicitamente anotados como históricos. Não altera essas branches ou main; nenhuma PR foi mesclada.

Um único workflow general-academic.yml preserva os recibos e upload de artefatos da #9 e acrescenta workflow_dispatch e push da candidata. O workflow paralelo da #10 não é copiado para evitar dois checks equivalentes. O evento pull_request continua habilitado; workflow_dispatch na interface depende das regras do GitHub e presença do workflow na branch padrão, não é prometido como já visível.

## Correções preservadas
Relatório sem diagnóstico acadêmico/fonte fixos; suíte completa de 20 testes; recibo técnico com contagens reais; recusa de suite vazia, skips e falhas; hashes dos arquivos e log; não sobrescrever saídas; checkout sem credenciais persistidas, contents:read, timeout e upload obrigatório.
Os 15 testes da #10 são a base anterior; não representam execução da versão ampliada. Restaurei os seis arquivos Python diretamente do commit remoto #9 numa nova pasta e executei ci.py: 20/20, zero falhas/erros/skips. Evidência em academic_lab/evidence/20261030_ci_restored.json; commit refere-se à fonte restaurada, não ao commit posterior do documento.

## Diagnóstico remoto: fato e limite
Run #10 41051788935 failure, job 124049380365 sem etapas retornadas. Check-run declara uma anotação. Tentativa de ler /check-runs/124049380365/annotations foi rejeitada pela política de endpoints do conector (HTTP 400, endpoint não permitido). Não é falha 404 do repositório. Não insistir por caminhos alternativos para contornar essa restrição.
O conector atual não fornece administração/billing. Leitura de UI administrativa exige ambiente apropriado e, conforme regra desta sessão, autorização para fallback de navegador; não foi feita.
Sem anotação acessível, runner_id=0 e duração curta não distinguem entre as causas administrativas. Não afirmar billing ou Actions desligado como causa comprovada. Não fazer reruns repetidos sem mudança relevante.

## Correção factual ao histórico
actions/checkout@v6 existe e aparece na documentação oficial:
https://docs.github.com/en/actions/tutorials/create-an-example-workflow
https://github.com/actions/checkout/blob/main/README.md
Não reduzir versão sob alegação de tag inexistente. Não ampliar para Allow all actions indiscriminadamente; verificar política e ações efetivamente exigidas.

## Próximo procedimento
1. Na conta titular, examinar resumo do run e sua anotação; copiar apenas a mensagem sem segredos.
2. Se política bloquear, permitir as ações oficiais exigidas, preservando permissões mínimas.
3. Se billing/cota bloquear, titular decide a regularização; nenhuma contratação ou orçamento autorizado por este documento.
4. Só após mudança relevante, rerodar candidata e conferir jobs, testes/recibo/artefatos vinculados ao mesmo commit.
5. Revisor independente examina candidata fixada, fontes e contraprovas. CI verde não substitui esse parecer.

## Windows e capacidades acadêmicas
Windows informado ligado; não houve conexão ao PC. Não instalar ou usar runner CoorDIA para este projeto. O CI GitHub-hosted não depende de Windows.
Não houve API de modelos, novo parecer acadêmico ou segunda revisão independente. Continua pendente a implementação acadêmica completa B1–B9 conforme os planos do expediente #8; esta consolidação fecha a divergência de branches, não a missão inteira.
Estado: TESTES_LOCAIS_REPRODUZIDOS; CI_REMOTO_BLOQUEADO_SEM_CAUSA_ADMINISTRATIVA_COMPROVADA; L4_NAO_HOMOLOGADO.
