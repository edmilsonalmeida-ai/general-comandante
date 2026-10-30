# GENERAL — piloto acadêmico

Primeiro caso: pré-projeto de doutorado, versão FINAL_SUBMISSAO de 26/09/2026.
Domínio exclusivo: GENERAL. Documentos, diretórios e resultados não são compartilhados com CoorDIA.

## O que foi executado em 30/10/2026

- Conferência offline do texto completo extraído do documento, com vínculo SHA-256.
- Detecção de objetivos, metodologia, cronograma e referências.
- Conferência textual dos marcadores de adequação à UEPG.
- Identificação das divergências de anos Ratts e Tetila.
- Oito testes de regressão, limites de diretório, domínio, integridade e recusa de aprovação indevida: PASS.

O texto integral, documentos pessoais e credenciais não são versionados. O JSON de resultado contém referência à fonte e hash apenas do texto extraído, não do DOCX original.

## Execução

```bash
python -m unittest discover -s academic_lab -p 'test_*.py' -v
python academic_lab/audit.py --general-root /caminho/privado/GENERAL --manifest manifest.json --output results/preflight.json
```

Manifesto dentro do diretório privado GENERAL:

```json
{
  "domain": "GENERAL",
  "source_domain": "GENERAL",
  "document_kind": "academic_project",
  "source_path": "project.txt",
  "source_reference": "referencia-ao-documento-original",
  "extracted_text_sha256": "sha256-do-texto-extraido"
}
```

## Fronteira com o SuperLAB L4

Este é um componente novo do GENERAL, não uma execução ou homologação do SuperLAB L4.
O revisor dual consultado na PR CoorDIA #251, commit 18bae1422da58856e32d840375ea1a40c19b6219, é destinado a relatórios sintéticos de segurança. Não aceita o manuscrito acadêmico real. Não foi alterado, reutilizado para enviar o projeto ou contornado com synthetic=true.

Não houve chamada externa, API de modelo, revisão independente, acesso ao runner Windows ou alteração do CoorDIA. Nenhum segredo é necessário para este piloto.

O resultado não contém nota acadêmica nem selo de submissão pronta. Originalidade, delimitação, metodologia, fatos, citações completas e diagramação exigem revisão específica. Os detectores de anos são regressões específicas dos dois casos encontrados, não auditoria bibliográfica universal. Os marcadores podem produzir falsos negativos; sua presença também não comprova qualidade.

## Separação dos documentos

- CoorDIA: permanece em seu próprio repositório e fontes escolares.
- GENERAL: código e recibos mínimos no general-comandante; manuscrito nas fontes pessoais autorizadas.
- O programa rejeita domínio ou origem declarados como CoorDIA, caminhos fora da raiz, links simbólicos e sobrescrita dos arquivos de entrada.
- Isso comprova os limites testados do componente, não isolamento de contas, credenciais ou do sistema inteiro.

## Parecer acadêmico desta sessão — interpretação do assistente

O projeto tem base aproveitável, mas ainda precisa de: delimitação dos casos e relação com Marãiwatsédé; demonstração da lacuna em diálogo com estudos anteriores; detalhamento das fontes, amostragem e alternativa ao campo; revisão integral das referências; carta e identificação de orientadores para UEPG.

Proposta de adaptação, não decisão adotada: linha Análises Socioeconômicas e Dinâmicas Regionais e Urbanas. As possibilidades de orientação devem ser verificadas na produção dos docentes.

Condição material: o edital UEPG 33/2026 estabelece curso presencial em tempo integral. Confirmar viabilidade com o vínculo profissional antes de decidir a candidatura.

Fonte oficial: https://www2.uepg.br/ppgg/wp-content/uploads/sites/161/2026/09/EDITAL-33-DE-SELECAO-DOUTORADO-2027.pdf

## Continuidade

O fluxo de revisão por critérios com evidências foi implementado em review.py. Recebe pareceres identificados sobre o mesmo texto, exige os seis critérios, verifica citações textuais e gera JSON e Markdown. Recusa citação inexistente, versão errada, identidade duplicada e alegação de independência. A verificação da presença de uma citação não valida sua interpretação.

```bash
python academic_lab/review.py --general-root /caminho/privado/GENERAL --manifest manifest.json --review session_review.json --output-dir results/academic-review
```

Execução real sobre o projeto: seis critérios cobertos, nove achados (dois pontos fortes e sete revisões necessárias). Todos os nove trechos foram encontrados no texto por comparação com normalização de espaços. A análise foi produzida pelo assistente desta sessão; o programa apenas conferiu vínculos e consolidou o parecer. Nenhum segundo modelo ou revisor independente foi executado.

Validação ampliada: 15 testes passaram, incluindo parecer CoorDIA, adulteração de fonte, citação fabricada, critério ausente e duplicação de revisor. Não há aprovação acadêmica automática. O relatório completo fica nas fontes pessoais do GENERAL; o repositório contém somente resumo e recibos mínimos.

OPENAI_API_KEY e XAI_API_KEY não estão configuradas neste ambiente de execução. Não se verificou a presença de segredos no GitHub ou no Windows. Este componente não implementa envio automático para esses provedores. Não rotular a consolidação offline como revisão multi-modelo ou L4 acadêmico homologado.
