# L4 do General — sequência real de cinco etapas (LAB)

O escopo é o caso fictício Ipê Azul. A contestação é feita pelo DeepSeek na 4ª
etapa. A revisão independente foi dispensada pelo titular em 09/12/2026.

1. Codex delimita a norma e pergunta.
2. DeepSeek responde e questiona a data.
3. Codex compara as datas, sem inventar valores.
4. DeepSeek contesta a hipótese de efeito financeiro automático.
5. Codex sintetiza em resposta à contestação.

Cada turno usa as respostas anteriores como dados e grava recibo, tokens e
hash do contexto no Windows. As duas chamadas DeepSeek compartilham o mesmo
banco de teto de US$ 2 do teste anterior. A reserva no pior cenário não é
cobrança; no retorno válido é liquidada pelo limite de custo calculado com
preços de pico. Uma chamada incerta permanece pendente e não é reenviada.
Codex usa a sessão ChatGPT, sem chave OpenAI. Não use material real no LAB.

A tarefa GitHub apenas prepara e verifica (não chama nenhum modelo). Depois
da preparação, o disparo pago continua manual, no PowerShell do computador
já autorizado:

```powershell
python.exe -I "$env:LOCALAPPDATA\GENERAL\general-eng-001\general_supertest_l4_06dae71.py" --execute
```

Ao fim, leia a linha JSON. Sem `--execute`, o programa verifica a preparação.
Com `--receipt`, relê comprovantes locais sem fazer chamadas. Não há merge,
uso de dados de alunos, apuração de remuneração individual ou protocolo
jurídico neste teste.
