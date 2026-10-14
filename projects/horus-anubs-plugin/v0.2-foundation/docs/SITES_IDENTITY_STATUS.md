# Identidade Sites — avanço da v0.2

O contrato do adapter agora é implementado em src/sites-identity.mjs e coberto por seis testes adicionais (20 testes totais PASS).

- Por padrão, origem não confiável é negada.
- Apenas subject propagado pelo gateway confiável pode identificar o usuário.
- Email, owner/scopes do cliente e acesso de serviço não autenticam o usuário.
- Proprietário permitido vem de configuração interna, não de argumento MCP.
- Consentimento server-side tem subject, prazo, revogação e classificação synthetic.
- Escopos fora da lista permitida são descartados.

## Pendente de integração real
isTrustedIngress é um contrato de servidor, não detector de autenticidade de headers.
Não definir como sempre verdadeiro em uma rota pública.
É necessário validar a garantia do gateway Sites de remover/substituir headers de identidade
e a disponibilidade desses headers no caminho MCP/OAuth.
Os testes utilizam Request e identidades fictícias, sem OAuth real.
Teste multiusuário e consentimento persistente continuam pendentes.
Nenhum novo endpoint ou ferramenta foi publicado.

## Permissão do Site verificada nesta etapa
A política atual permite apenas o proprietário: um usuário, zero editores adicionais,
zero visitantes externos e zero grupos. Link não concede acesso.
Isso descreve a autorização de usuários, não certifica acesso operacional da infraestrutura.
Nenhum email, token ou identidade real foi gravado neste relatório.
