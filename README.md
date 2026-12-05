# SkateZone 🛹

Plataforma colaborativa para encontrar pistas de skate, acompanhar eventos e conectar a comunidade skatista.

**🔗 Acesse:** https://d17t9n8t16xwep.cloudfront.net

![tela principal do site](pulumi\web-react\public\skatezone-gif.gif)

## Sobre o projeto

O SkateZone nasceu para resolver a fragmentação de informações no universo do skate. Ele funciona como um hub comunitário onde skatistas:

- encontram pistas e spots no mapa, filtram por tipo e estrutura e veem as mais próximas;
- cadastram novas pistas com fotos, estruturas (corrimão, half, bowl…) e avaliam a infraestrutura;
- acompanham a agenda de campeonatos, jams e aulas, inclusive os eventos perto de si;
- marcam interesse em eventos e recebem lembretes por e-mail;
- têm perfil com foto e histórico de atividades;
- contam com moderação feita por administradores.

## Stack

| Camada | Tecnologias |
| --- | --- |
| Front-end | React, Vite, Leaflet (mapas), Google Identity (login) |
| Back-end | AWS Lambda (Python 3.11), API Gateway HTTP API com autorizador JWT próprio |
| Dados | DynamoDB (usuários, pistas, eventos, notificações, atividades), S3 para fotos |
| Entrega | CloudFront servindo o site e as fotos |
| Infraestrutura como código | Pulumi (Python) para produção, AWS SAM + DynamoDB Local para desenvolvimento |
| CI/CD | GitHub Actions: testes, build e deploy automático a cada push na `main` |

## Arquitetura

```
Navegador ──► CloudFront ──► S3 (site React + fotos)
    │
    └──► API Gateway (HTTP API) ──► Autorizador JWT (Lambda)
                   │
                   └──► Lambdas por rota ──► DynamoDB / S3
                                     └──► Lambda agendada de lembretes (SMTP)
```

- O login troca o token do Google por um JWT da aplicação (HS256).
- Rotas protegidas passam pelo autorizador, que injeta `userId`, `email`, `name` e `role` no contexto da Lambda.
- Permissões de administrador (RBAC) são verificadas dentro das Lambdas de moderação.

Detalhes completos, incluindo o modelo de dados, em [docs/arquitetura-e-dados.md](docs/arquitetura-e-dados.md). As rotas da API estão em [docs/API_DOCS.md](docs/API_DOCS.md).

## Como executar

O passo a passo para rodar localmente (DynamoDB Local + SAM + Vite) está em [docs/como-executar.md](docs/como-executar.md).

Em resumo, a produção não é implantada à mão: todo push na `main` passa pelo pipeline, que roda os testes, gera o build do front e executa `pulumi up` na stack `prod`.

## Testes

```bash
# back-end (Lambdas)
cd aws-sam && python -m unittest discover -s tests

# front-end (funções utilitárias)
cd pulumi/web-react && npm test
```

## Documentação

- [Requisitos](docs/requisitos.md)
- [Regras de negócio](docs/regras-de-negocio.md)
- [Casos de uso](docs/casos-de-uso.md)
- [Fluxogramas](docs/fluxogramas)
- [Arquitetura e dados](docs/arquitetura-e-dados.md)
- [API](docs/API_DOCS.md)

## Autoras

Desenvolvido por **Beatriz Coan** e **Letícia Furlan**.

Contato: [skatezoneclub@gmail.com](mailto:skatezoneclub@gmail.com)

© 2026 SkateZone. Todos os direitos reservados.
