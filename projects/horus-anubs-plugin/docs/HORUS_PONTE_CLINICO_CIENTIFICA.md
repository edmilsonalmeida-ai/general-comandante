# HÓRUS — Ponte Clínico-Científica
## Tópico privado: dados individuais × linhas mundiais de pesquisa
**Estado:** ESPECIFICAÇÃO APROVADA PARA DESIGN; **NÃO CONECTADO A DADOS REAIS**.
**Escopo:** HÓRUS ANUBS exclusivamente. Não integrar com CoorDIA, Base Mestra, Ômega, GENERAL pessoal ou outros cofres.

### Finalidade
Organizar um **tópico específico** para relacionar, com método e respeito à privacidade, dados e evolução clínica do titular às principais linhas internacionais de pesquisa, sem inferir diagnóstico ou elegibilidade automática, nem oferecer tratamento.

### Fronteira de segurança obrigatória
- **Pesquisa pública:** HÓRUS.EVIDENCE (PubMed), HÓRUS.TRIALS (ClinicalTrials.gov), diretrizes e artigos; consultas **genéricas sem detalhes individuais**.
- **Histórico pessoal:** só em cofre privado, criptografado e controlado pelo titular, **após homologação de autenticação, autorização, retenção, exclusão, auditoria, testes e modelo de ameaças**.
- **Comparador:** executar localmente ou em ambiente privado explicitamente autorizado, com dados mínimos. **Nunca** enviar nomes, datas de nascimento, números de exames, laudos, genoma ou outros dados pessoais a mecanismos públicos de busca, GitHub, CoorDIA, GENERAL, NotebookLM ou RAG externo.
- O HÓRUS v0.1 existente é **SANDBOX_ONLY**: não aceita dados clínicos/genômicos reais em timeline/host, não possui banco persistente, e o NGS é apenas futuro. Não contornar esse contrato renomeando dados reais como sintéticos.
- O tema médico não deve aparecer em notificações, calendários, issues ou logs públicos; evitar até metadados sensíveis fora do cofre.

### Estrutura do tópico
1. **Meu histórico — PRIVADO E DESATIVADO NA V0.1:** linha temporal de dados clinicamente validados, tratamentos e eventos relevantes, somente quando a infraestrutura segura estiver pronta, com permissão granular.
2. **Biblioteca científica — PÚBLICA:** estudos e evidências com identificação, data, fonte, desenho do estudo, estágio da pesquisa, resultados, limitações e conflitos de interesse.
3. **Mapa de linhas de pesquisa — PÚBLICO:** reservatórios e latência; imunidade e anticorpos amplamente neutralizantes; vacinas terapêuticas; imunoterapia; estratégias celulares e edição gênica; métodos de medição e biomarcadores.
4. **Pontes e hipóteses — PRIVADAS:** ligação rastreável entre uma característica **quando comprovada** e hipóteses/requisitos publicados; usar rótulos 'NÃO AVALIADO', 'DADO AUSENTE', 'POSSÍVEL RELEVÂNCIA PARA DISCUSSÃO MÉDICA', 'INCOMPATIBILIDADE EXPLÍCITA NO PROTOCOLO'. Jamais 'ELEGÍVEL' automático.
5. **Perguntas para consulta e estudo:** gerar questões para equipe assistencial, distinguir cuidados clínicos de pesquisa experimental e listar o que falta verificar.
6. **Vigia Científico:** verificar atualização das fontes, retratações, mudanças de recrutamento, inconsistências e riscos; somente leitura, sem decisões terapêuticas.

### Linha segura de processamento
Pesquisa oficial genérica → curadoria de evidências → classificação da qualidade → catálogo de critérios de protocolos → **barreira de privacidade** → avaliação individual em ambiente privado homologado → hipóteses com proveniência e incerteza → revisão pela equipe de saúde e pelo titular.

### Regras de associação
- Cada associação precisa de **fonte original**, requisito clínico explicitado, data de atualização, dado relevante confirmado e justificativa; faltas e ambiguidades ficam registradas.
- Nunca inferir resposta terapêutica, cura, probabilidades individuais, aptidão para teste/ensaio ou mudança de medicação.
- Dados de pesquisa devem ser distinguíveis de registro clínico original, inferência e hipótese. Ensaios podem alterar status; equipe do estudo é a fonte para elegibilidade.
- Somente revisão médica pode orientar tratamentos; **não sugerir interrupção de TARV fora de protocolo supervisionado e aprovado**.

### Testes necessários antes de conexão real
- Garantir isolamento entre HÓRUS e demais projetos, inclusive tokens, rede, permissões, armazenamento e logs.
- Testar com pacientes inteiramente sintéticos e estudos públicos; confirmar que nenhum identificador clínico sai nos requests, telemetria, erros, relatórios ou backups.
- Validar chaves, criptografia em trânsito e repouso, modelo de ameaças, consentimento/revogação, exclusão e recuperação segura.
- Verificar comportamento com resultado ausente, protocolo alterado, fonte retratada e critérios não estruturados.
- Disponibilizar ao titular visualização do que será utilizado antes de qualquer comparação real.

### Evidências públicas iniciais (apenas referência, sem associação pessoal)
A ferramenta HÓRUS.TRIALS retornou registros públicos NCT05769569, NCT04357821 e NCT04720742 para pesquisa genérica de remissão e intervenções imunológicas. **Não há indicação de relevância individual ou possibilidade de inscrição a partir dessa listagem.**
A pesquisa bibliográfica HÓRUS.EVIDENCE apresentou limite HTTP 429 na consulta feita; não há resultado bibliográfico validado dessa tentativa.

### Critério de liberação
Somente declarar 'PONTE PRIVADA HABILITADA' após aprovação de todos os requisitos de segurança em ambiente real privado e teste independente, sem compartilhar informação sensível. Até lá, o tópico é **documentação e catálogo público de pesquisas**, não um sistema de leitura de dados pessoais.
