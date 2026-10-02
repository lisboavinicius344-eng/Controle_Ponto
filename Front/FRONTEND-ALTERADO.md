PONTO MIRO — REESTILIZAÇÃO DE FRONT-END

Este pacote altera somente a camada visual do projeto.

Mantidos sem alteração:
- app.py
- Config/database.py
- rotas Flask
- regras de autenticação e autorização
- consultas e operações do banco
- métodos POST/GET existentes

Alterados:
- templates/login.html
- templates/funcionario/*.html
- templates/responsavel/*.html
- templates/admin/*.html
- static/css/dashboard.css
- static/css/login.css

Conceito visual:
- fundo escuro #05080b / #0e1319
- ciano #00f0e5
- amarelo #ffd800
- branco de alto contraste
- cards escuros, linhas finas e glow discreto
- arcos e pontos como elementos visuais
- navegação lateral consistente
- foco visual no registro de ponto

Não há dependência de JavaScript para o funcionamento das rotas principais. O pequeno JavaScript do login continua apenas para mostrar/ocultar a senha e o alerta de recuperação ainda não implementada.
