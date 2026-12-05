# Arquitetura e Modelagem de Dados

Este documento atende ao **RF05**: descreve a arquitetura do SkateZone em produção e a modelagem dos dados (tabelas do DynamoDB, atributos, relacionamentos e padrões de acesso). Ele reflete o código em `pulumi/__main__.py` (infraestrutura) e em `aws-sam/` (Lambdas).

## 1. Arquitetura

O SkateZone é uma aplicação **serverless** na AWS (região `sa-east-1`). O front é um SPA em React servido por CloudFront. O backend é uma API HTTP em que cada rota é uma função Lambda em Python 3.11. Os dados ficam no DynamoDB e as fotos no S3. Toda a infraestrutura é criada pelo Pulumi (IaC, RF09) e publicada pela pipeline do GitHub Actions a cada push na `main` (CI/CD, RF10).

```mermaid
flowchart LR
    nav["Navegador<br/>React + Leaflet"] -->|HTTPS| cf[CloudFront]
    cf -->|"/ (site)"| s3site["S3: site<br/>HTML, JS, CSS"]
    cf -->|"/photos/*"| s3fotos["S3: fotos"]
    cf -->|"/tracks /events /login<br/>/profile /users /admin"| api["API Gateway<br/>HTTP API"]
    api -->|rotas protegidas| auth["Lambda Authorizer<br/>valida o JWT"]
    api --> lambdas["Lambdas<br/>uma por rota"]
    lambdas --> ddb[("DynamoDB<br/>5 tabelas")]
    lambdas -->|upload e remoção| s3fotos
    nav -.->|login| google["Google Identity"]
    lambdas -.->|valida o token| google
    cron["EventBridge<br/>todo dia 09:00"] --> notif["Lambda<br/>send_notifications"]
    notif --> ddb
    notif -->|SMTP| email["E-mail do usuário"]
```

| Componente | Serviço AWS | Papel |
| --- | --- | --- |
| Front-end | S3 + CloudFront | Serve o SPA (React + Vite) com HTTPS e domínio próprio |
| Fotos | S3 (bucket `skatezone-photos-bucket`) + CloudFront | Guarda as fotos das pistas, servidas em `/photos/*` (RNF04) |
| API | API Gateway (HTTP API) | Recebe as chamadas do front e roteia para as Lambdas |
| Autorização | Lambda Authorizer (`aws-sam/authorizer`) | Valida o JWT da aplicação e repassa `userId`, `email`, `name` e `role` (RF03) |
| Regras de negócio | AWS Lambda (Python 3.11) | Uma função por rota, sem servidor para manter; escala sozinha (RNF05) |
| Dados | DynamoDB (sob demanda) | Cinco tabelas; cobra só pelo uso (RNF03) |
| Lembretes | EventBridge + Lambda + SMTP | Envia e-mail 7 dias e 1 dia antes dos eventos de interesse (RF06, RF15) |
| Infraestrutura | Pulumi (Python) | Cria e atualiza todos os recursos acima (RF09) |
| CI/CD | GitHub Actions | Testa, faz o build e roda `pulumi up` a cada push na `main` (RF10) |

### Autenticação

1. O usuário entra com o Google no front e recebe um **ID Token** do Google.
2. O front envia esse token para `POST /login`. A Lambda confere a assinatura, o emissor, o Client ID e se o e-mail é verificado.
3. Na primeira entrada, o usuário é criado na tabela `users`. A Lambda devolve um **JWT próprio** (HS256, 24 horas) com `sub`, `email`, `name` e `role`.
4. Nas rotas protegidas, o front manda `Authorization: Bearer <JWT>`. O authorizer valida o token antes de a Lambda rodar. O usuário de cada operação sempre vem do token, nunca do corpo da requisição.

### Ambientes (RF08)

| Ambiente | Como roda | Dados |
| --- | --- | --- |
| Desenvolvimento | `sam local start-api` + DynamoDB Local em Docker (`aws-sam/docker-compose.yaml`) | Tabelas locais, populadas pelo `seed.py`; fotos gravadas no próprio item (sem S3) |
| Produção | Stack `beatrizzcoan-org/prod` do Pulumi | DynamoDB e S3 na AWS |

## 2. Modelagem de Dados

### 2.1. Visão geral

O banco é o **DynamoDB**, um banco NoSQL de chave-valor. Em vez de várias tabelas normalizadas, o modelo agrupa no mesmo item o que é lido junto:

* **Avaliações e fotos ficam dentro do item da pista** (`ratings` e `photos`). A tela de detalhes carrega tudo em uma leitura só.
* **Os interessados ficam dentro do item do evento** (`interested_users`).
* **As fotos em si ficam no S3.** No banco fica só o caminho (`/photos/...`), como pede o RNF04.

Todas as tabelas usam cobrança sob demanda (`PAY_PER_REQUEST`) e não têm índices secundários.

### 2.2. Diagrama entidade-relacionamento

As caixas `RATING` e `PHOTO` não são tabelas: são listas guardadas dentro do item da pista.

```mermaid
erDiagram
    USERS ||--o{ TRACKS : "cadastra (created_by)"
    USERS ||--o{ EVENTS : "cria (created_by)"
    USERS }o--o{ EVENTS : "tem interesse (interested_users)"
    USERS ||--o{ RATING : "avalia (user_id)"
    USERS ||--o{ PHOTO : "envia (user_id)"
    USERS ||--o{ ACTIVITIES : "gera (user_id)"
    TRACKS ||--o{ RATING : "contém (ratings)"
    TRACKS ||--o{ PHOTO : "contém (photos)"
    EVENTS }o--o| TRACKS : "acontece em (track_id, opcional)"
    EVENTS ||--o{ NOTIFICATIONS : "gera lembretes"
    USERS ||--o{ NOTIFICATIONS : "recebe"

    USERS {
        string id PK "sub do Google"
        string email
        string name
        string picture
        string city
        string stance "regular ou goofy"
        string role "user ou admin"
        number created_at
    }
    TRACKS {
        string id PK "UUID"
        string name
        string type
        string address
        number lat
        number lng
        list structures
        list ratings
        list photos
        string created_by FK
        boolean approved
        number created_at
    }
    RATING {
        string user_id FK
        string user_name
        number rating "1 a 5"
        string comment
        string image_url
        number created_at
    }
    PHOTO {
        string id "UUID"
        string url "/photos/..."
        string user_id FK
        number created_at
    }
    EVENTS {
        string id PK "UUID"
        string name
        string date "YYYY-MM-DD"
        string location
        string description
        string type
        string organizer
        string track_id FK
        number lat
        number lng
        set interested_users
        string created_by FK
        number created_at
    }
    NOTIFICATIONS {
        string id PK "evento + usuário + dias"
        string event_id FK
        string user_id FK
        number days_before
        string status "pending, sent ou failed"
        string sent_at
    }
    ACTIVITIES {
        string user_id PK
        string sk "epoch + uuid"
        string action
        string title
        string details
        number created_at
    }
```

### 2.3. Tabelas

Tipos do DynamoDB: **S** texto, **N** número, **BOOL** booleano, **L** lista, **M** mapa, **SS** conjunto de textos. Datas de auditoria (`created_at`, `updated_at`, `moderated_at`) são números em segundos desde 1970 (epoch).

#### `users`

Um item por usuário, criado no primeiro login.

| Atributo | Tipo | Chave | Descrição |
| --- | --- | --- | --- |
| `id` | S | Partição | Identificador do Google (`sub` do ID Token) |
| `email` | S | | E-mail verificado da conta Google |
| `name` | S | | Nome exibido, editável no perfil (até 80 caracteres) |
| `picture` | S | | Foto de perfil: a da conta Google ou uma enviada pelo usuário (`/photos/users/...`, RF24) |
| `city` | S | | Cidade informada no perfil |
| `stance` | S | | Base do skatista: `regular` ou `goofy` |
| `role` | S | | `user` (padrão) ou `admin` |
| `created_at` | N | | Data de criação |

#### `tracks`

Um item por pista. Avaliações e fotos ficam dentro do item.

| Atributo | Tipo | Chave | Descrição |
| --- | --- | --- | --- |
| `id` | S | Partição | UUID gerado no servidor |
| `name` | S | | Nome da pista |
| `type` | S | | Tipo da pista; o front oferece `Street`, `Park`, `Mini Ramp` e `Plaza` |
| `address` | S | | Endereço ou referência |
| `lat`, `lng` | N | | Coordenadas (validadas: -90 a 90 e -180 a 180) |
| `structures` | L de S | | Estrutura disponível (RF19), de uma lista fixa: corrimão, bowl, iluminação etc. |
| `ratings` | L de M | | Avaliações (RF20); veja a tabela abaixo |
| `photos` | L de M | | Fotos (RF21); veja a tabela abaixo |
| `created_by` | S | | `id` do usuário que cadastrou |
| `approved` | BOOL | | Resultado da moderação (ausente = pendente) |
| `moderated_by`, `moderated_at` | S, N | | Quem moderou e quando |
| `created_at`, `updated_at` | N | | Auditoria |

Cada item de `ratings`:

| Atributo | Tipo | Descrição |
| --- | --- | --- |
| `user_id` | S | Autor; no máximo **uma avaliação por usuário** em cada pista |
| `user_name` | S | Nome do autor no momento da avaliação |
| `rating` | N | Nota de 1 a 5 |
| `comment` | S | Comentário (até 1000 caracteres) |
| `image_url` | S | Foto da avaliação (opcional; caminho `/photos/...`) |
| `created_at`, `updated_at` | N | Auditoria |

Cada item de `photos`:

| Atributo | Tipo | Descrição |
| --- | --- | --- |
| `id` | S | UUID da foto, usado em `DELETE /tracks/{id}/photos/{photoId}` |
| `url` | S | Caminho no S3 servido pelo CloudFront (`/photos/tracks/<pista>/<foto>.jpg`) |
| `user_id` | S | Quem enviou |
| `created_at` | N | Data do envio |

A **média de avaliação** (RF22) não é gravada: é calculada a partir de `ratings` sempre que a pista é lida ou avaliada, então nunca fica desatualizada.

#### `events`

| Atributo | Tipo | Chave | Descrição |
| --- | --- | --- | --- |
| `id` | S | Partição | UUID gerado no servidor |
| `name` | S | | Nome do evento |
| `date` | S | | Data no formato `YYYY-MM-DD` |
| `location` | S | | Local ou pista, em texto |
| `description` | S | | Descrição |
| `type` | S | | Tipo/modalidade (RF11): `Campeonato`, `Best Trick`, `Sessão / Jam`, `Aula / Workshop`, `Exibição` ou `Outro` |
| `organizer` | S | | Organizador (até 120 caracteres) |
| `track_id` | S | | Pista do evento, quando houver |
| `lat`, `lng` | N | | Posição no mapa |
| `interested_users` | SS | | `id` dos usuários com interesse (RF14) |
| `created_by` | S | | `id` de quem criou |
| `created_at`, `updated_at` | N | | Auditoria |

#### `notifications`

Um item por lembrete enviado (ou tentado). Serve para **não mandar o mesmo e-mail duas vezes**: a Lambda só envia se conseguir criar o item.

| Atributo | Tipo | Chave | Descrição |
| --- | --- | --- | --- |
| `id` | S | Partição | `<event_id>#<user_id>#<dias_antes>` |
| `event_id` | S | | Evento lembrado |
| `user_id` | S | | Destinatário |
| `days_before` | N | | 7 ou 1 |
| `channel` | S | | `email` |
| `status` | S | | `pending`, `sent` ou `failed` (falhas podem ser reenviadas no dia seguinte) |
| `created_at`, `sent_at` | S | | Data e hora (ISO 8601, horário de Brasília) |
| `message_id`, `error` | S | | Identificador do e-mail enviado ou motivo da falha |

#### `activities`

Log das operações de cada usuário (RF07), lido em "Meu histórico" (RF25).

| Atributo | Tipo | Chave | Descrição |
| --- | --- | --- | --- |
| `user_id` | S | Partição | Usuário que fez a operação |
| `sk` | S | Ordenação | `<epoch com 11 dígitos>#<uuid>`: a ordem da chave é a ordem cronológica |
| `action` | S | | `account_created`, `login`, `track_created`, `rating_saved`, `track_moderated`, `event_deleted`, `interest_added` etc. |
| `title` | S | | Nome da pista ou do evento |
| `details` | S | | Resumo da operação |
| `created_at` | N | | Data da operação |

### 2.4. Padrões de acesso

| Necessidade | Rota | Operação no DynamoDB |
| --- | --- | --- |
| Entrar com Google | `POST /login` | `GetItem` em `users`; `PutItem` na primeira entrada |
| Ver e editar o perfil | `GET` / `POST /profile` | `GetItem` / `UpdateItem` em `users` |
| Mapa de pistas | `GET /tracks` | `Scan` paginado em `tracks` |
| Pistas próximas | `GET /tracks/nearby` | `Scan` em `tracks` e cálculo de distância (Haversine) na Lambda |
| Detalhes da pista | `GET /tracks/{id}` | `GetItem` em `tracks` |
| Cadastrar / editar / excluir pista | `POST` / `PUT` / `DELETE /tracks` | `PutItem` / `UpdateItem` / `DeleteItem` com condição de autoria |
| Avaliar | `POST /tracks/{id}/ratings` | `GetItem` + `UpdateItem` condicional na lista `ratings` |
| Enviar / remover foto | `/tracks/{id}/photos` | `PutObject` / `DeleteObject` no S3 + `UpdateItem` na lista `photos` |
| Agenda | `GET /events` | `Scan` paginado em `events`; com login, `BatchGetItem` em `users` (nome e foto dos interessados) |
| Interesse | `POST /events/{id}/interest` | `UpdateItem` em `interested_users` |
| Histórico | `GET /users/history` | `Query` em `activities` (mais recentes primeiro, até 100) + `Scan` em `events` |
| Lembretes | EventBridge (diário) | `Scan` em `events`, `GetItem` em `users`, `PutItem` condicional em `notifications` |

### 2.5. Decisões e limites

* **Concorrência nas avaliações (RNF08).** Cada escrita em `ratings` usa uma condição: a lista não pode ter mudado desde a leitura (`size(ratings) = :n`, ou o mesmo `user_id` na mesma posição). Se outra pessoa avaliou no meio, a Lambda relê e tenta de novo, até 3 vezes. Nenhuma avaliação se perde, e a média é sempre calculada sobre a lista atual.
* **Autoria verificada no banco.** Edição e exclusão usam `ConditionExpression` com `created_by = :uid` (ou só existência, para admin), então a regra vale mesmo com duas requisições ao mesmo tempo.
* **Limite de 400 KB por item.** Avaliações e fotos dentro da pista funcionam bem porque as fotos ficam no S3 e o item guarda só o caminho. Se uma pista passar de centenas de avaliações, o próximo passo é mover `ratings` para uma tabela própria, com a pista como chave de partição.
* **Leituras por `Scan`.** O mapa, as pistas próximas e a agenda leem a tabela inteira. Para o volume atual (dezenas a centenas de itens) isso é simples e barato. Com milhares de pistas, as pistas próximas pediriam um índice geográfico (geohash) e a agenda um índice por data.
* **Dados pessoais (RNF06).** Visitantes sem login veem só quantas pessoas têm interesse em um evento, não quem são. Os e-mails dos usuários não aparecem nos logs nem nas respostas públicas. As fotos ficam em bucket privado, lidas só pelo CloudFront.
