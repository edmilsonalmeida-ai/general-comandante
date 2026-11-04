# HÓRUS ANUBS / MICÉLIO G0–G6 — REGRA DE CONTROVÉRSIA CIENTÍFICA
**Data:** 02/11/2026 | **Origem:** determinação direta do titular | **Prioridade:** posterior à REGRA Nº 1 (isolamento absoluto GENERAL/HÓRUS × CoorDIA).

## Regra
**Nenhum agente pode negar categoricamente um resultado experimental publicado só porque sua conclusão difere da publicação.** Tem obrigação de consultar e confrontar o artigo primário, o desenho experimental, os ensaios, os controles, as amostras e análises, os resultados, figuras/tabelas, limitações e suplementos, quando acessíveis. A reputação do periódico aumenta a atenção metodológica, não substitui a prova nem torna o estudo infalível.

### Três distinções que não podem ser confundidas
1. **Resultado observado no estudo** (p.ex., inativação de β-catenina em camundongo interrompendo odontogênese): negar exige avaliar o experimento original e contraprovas.
2. **Interpretação ou generalização dos autores** (p.ex., esse resultado explicaria redução ancestral de caninos humanos): pode ser criticada sem desmentir o que o estudo observou.
3. **Uso inadequado de citação** (p.ex., artigo de WNT/TCF1 atribuído a HS3ST3A1): corrigir o DOI e a inferência, não afirmar que o artigo original é falso.

## Algoritmo obrigatório
G0. Consultar registros do Micélio GENERAL e identificar o artigo contestado; manter o conteúdo ORIGINAL e a crítica separados.
G1. Recuperar DOI, ano, versão, publicação, erratas/retrações, e o trabalho original. Preferir SciSpace, Europe PMC/PMC, PubMed e editor/pesquisador oficiais; metadados e resumos isolados são insuficientes para contestar dados.
G2. Ler a pergunta, hipótese, espécie, tecido, população, desenho do ensaio, grupo controle, n, parâmetros, análise estatística, figuras/tabelas e limitações. Verificar suplemento, quando existir. Se não for acessível, registrar quais elementos faltam.
G3. Escrever exatamente **qual afirmação** do estudo é contestada, distinguir relato experimental de interpretação e construir contraprovas com DOI, método e limites.
G4. Se artigo/ensaio indisponível, registrar `PENDENTE_VERIFICACAO_PRIMARIA`, não "falso", "refutado", "inexistente" ou "não tem efeito".
G5. Quando a leitura primária e a crítica estiverem documentadas, marcar `CONTESTACAO_DOCUMENTADA_AGUARDA_VALIDACAO_INDEPENDENTE`; **o acesso ao artigo por si só não comprova o agente**. Revisão independente é necessária para um parecer científico definitivo em controvérsia substantiva.
G6. Registrar no Micélio: artigo DOI, URL e hash do original, métodos/resultados vistos, material ausente, tese do agente, contraevidência, parecer, data, modelo/versão, custos, evidências do SUPERLAB e decisão humana. **Não modificar artefatos anteriores.**

## Implementação no SUPERLAB
- `primary_evidence_gate.py`: consulta pública de uma lista fixa de artigos primários open access via Europe PMC, valida DOI, identifica seções de métodos/resultados e cria manifestos com hashes. **Não garante leitura de todos os gráficos/suplementos e não interpreta sozinho validade científica**.
- `test_primary_evidence_gate.py`: testes adversariais com XML sintético; recusa DOI trocado, fontes inacessíveis, leitura parcial e validação automática de uma refutação.
- `superlab_interactive_l4.py`: orienta os agentes a fornecer `paper_disputes` e recebe o manifesto de métodos/resultados da literatura quando executado via API; o relatório guarda também resultados dos portões de verificação. Se o manifesto necessário não estiver disponível, a execução paga é bloqueada.
- `.github/workflows/horus-l4-windows-offline-20261102.yml`: executa os testes offline no Windows e, **somente em um despacho pago separado autorizado**, recupera artigos antes dos modelos; sem chamada paga em push/PR ordinário.

## Aplicação aos erros científicos L4 anteriores
- Chen et al., Developmental Biology (2009) DOI 10.1016/j.ydbio.2009.07.015, PMC2752344: desativação tecidual de β-catenina em camundongo interrompe odontogênese na fase de broto. Não negar esse resultado sem ler o experimento; não extrapolar automaticamente para redução dos caninos hominíneos.
- Keele et al., Nature (2009) DOI 10.1038/nature08200, PMC2872475: estudo observacional longitudinal em 94 chimpanzés, 17 infectados e 77 não infectados, com imunopatologia e mortalidade associadas ao SIVcpz; controles e limitações da inferência observacional devem ser considerados.
- Wen et al. DOI 10.1080/22221751.2022.2026198: não sustenta uma inferência específica de causalidade HS3ST3A1/gp120; corrigir o uso da referência, sem negar seus resultados WNT/TCF1.

## Estado e limites
**PROTOCOLO CRIADO EM LAB**; publicação em produção e execução paga adicional NÃO são autorizadas por este documento. Resultados do SUPERLAB anteriores permanecem íntegros. Testes Windows em branch LAB só devem ser declarados aprovados após logs completos no commit exato.

**REGRA Nº 1 INVIOLÁVEL:** arquivos, agentes, memórias, runners, credenciais e dados do GENERAL/HÓRUS não cruzam a fronteira do CoorDIA. Estudo de caso no GENERAL não deve ser inserido no Micélio do CoorDIA.
