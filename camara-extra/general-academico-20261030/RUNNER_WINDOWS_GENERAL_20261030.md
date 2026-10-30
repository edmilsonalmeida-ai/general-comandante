# Runner Windows exclusivo GENERAL — preparação
Data: 30/10/2026. Protocolo GENERAL-ACADEMICO-CE-20261030-001.
O Windows precisa estar ligado para executar esta etapa.

## Estado real
Titular informou PC ligado; registro/Online ainda não comprovados. A integração recusou GET actions/runners por endpoint não permitido. Não houve instalação remota, acesso ao PC nem tentativa de obter token.
Template WINDOWS_GENERAL_WORKFLOW.yml.example não é workflow ativo. Não alterar #10 nem disparar trabalho antes de confirmar o executor próprio. Candidata de referência: #11, com 20 testes, recibos e relatório corrigido.

## Instalação na máquina
Abrir https://github.com/edmilsonalmeida-ai/general-comandante/settings/actions/runners/new
Selecionar Windows x64. Usar a URL, versão e conferência de integridade mostradas pelo GitHub; não substituir por versão inventada.
Pasta exclusiva C:\actions-runner-general fora de sincronizadores. Não reaproveitar pasta/identidade/credenciais do CoorDIA.
Executar download e expansão conforme a página. Em seguida iniciar config.cmd --url https://github.com/edmilsonalmeida-ai/general-comandante --labels general-lab --name GENERAL-LAB-WINDOWS e fornecer o token no prompt local; se a versão exigir a flag --token, usar o comando oficial exclusivamente no PC. Nunca enviar token ao chat, issue ou commit.
Python 3.12+ precisa existir no PATH da identidade que executa o runner. Instalação para usuário interativo pode não alcançar conta de serviço.

## Correção importante: serviço Windows
Não usar svc.cmd install/start como instrução padrão. No Windows, a opção de serviço faz parte de config.cmd, executado como Administrador quando necessário; selecionar a instalação como serviço durante essa configuração.
Se já configurado sem serviço, seguir procedimento oficial de remover/reconfigurar somente este runner GENERAL para habilitar serviço. Não remover runner CoorDIA.
Alternativa de primeiro teste: .\run.cmd, janela aberta, sem rodar simultaneamente serviço e processo interativo para o mesmo runner.
Executar serviço com identidade própria GENERAL; não herdar conta escolar. Elevação para configuração não autoriza executar permanentemente todos os jobs como Administrador.

## Pré-requisitos da suíte no Windows
Os testes de segurança criam links simbólicos. A conta do runner precisa conseguir criá-los (por exemplo modo Desenvolvedor ou direito específico adequado). Não converter falha de symlink em skip para obter verde.
O template usa shell pwsh: PowerShell 7 precisa estar no PATH. Caso não esteja disponível, adaptar e testar shell powershell explicitamente, sem presumir equivalência.
Configurar PATH, acesso ao workspace e diretório de evidências sob a conta efetiva de serviço; não apenas no terminal do titular.

## Confirmação antes de ativar
No GitHub, Settings → Actions → Runners deve mostrar GENERAL-LAB-WINDOWS Online, labels self-hosted/Windows/X64/general-lab e escopo repository general-comandante.
Uma label sozinha não comprova isolamento de contas/arquivos. Não registrar neste projeto o runner coordia-lab. Conferir identidade, pastas, permissões e ausência de credenciais escolares.
Após evidência Online, ativar template em .github/workflows/general-academic-windows.yml na candidata, selecionar commit e executar manualmente. Manter workflow Ubuntu histórico separado; não alegar que self-hosted resolve qualquer bloqueio administrativo de Actions.
O template manual evita agendar PR automaticamente no PC. workflow_dispatch pode exigir presença do workflow na branch padrão; como não há autorização para merge, disponibilidade do botão deve ser verificada antes de prometer execução. Se não houver botão, preparar disparo por push explicitamente restrito à candidata após confirmação Online.
Aceite: runner real identificado, 20+ testes completos sem falhas/skips, receipt/log/SHA256SUMS e artefato recuperável; revisão independente continua separada.
Sem instalação/registro comprovado, estado PREPARADO, não EXECUTADO.

## Fontes oficiais
https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners
https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/configure-the-application
https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/use-in-a-workflow
