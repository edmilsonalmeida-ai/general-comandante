# CI do GENERAL · Testes unitários

O [workflow de testes Python](../../.github/workflows/general-python-unit-tests.yml) roda em pull requests destinados à main que alterem arquivos Python em core, general_executor ou tests, ou o próprio workflow. A execução usa o runner padrão ubuntu-24.04 em repositório público, Python 3.12, ações fixadas por SHA, leitura de conteúdo e limite de cinco minutos. Uma atualização do mesmo PR cancela a execução anterior.

Para reproduzir na raiz do repositório, execute

```sh
python -m unittest discover -s tests -v
```

Não há instalação de dependências do projeto, uso de segredos de aplicação, publicação de artefatos ou implantação. Os testes usam bancos SQLite temporários e simulam as chamadas do executor. A configuração do teste nativo de PostgreSQL é lida apenas quando ele inicia o binário. Esse ensaio separado exige PG_BINDIR e não é executado por unittest.

Confira o commit, o job e o log de testes na [aba de verificações do PR #40](https://github.com/edmilsonalmeida-ai/general-comandante/pull/40/checks). Um resultado local não confirma a execução hospedada. A aprovação do CI comprova os testes do código, sem atestar aprendizagem individual.
