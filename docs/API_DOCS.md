# Documentação da API RESTful

Esta documentação descreve os endpoints, parâmetros e respostas da API serverless do SkateZone, construída com **AWS API Gateway**, **AWS Lambda (Python 3.11)** e **Amazon DynamoDB**. Ela reflete o código em `aws-sam/` e as rotas publicadas por `pulumi/__main__.py`.

## 1. Informações Gerais

* **URL Base (Local / SAM):** `http://127.0.0.1:3000`
* **URL Base (Produção):** a mesma origem do site (CloudFront). O front chama `/tracks`, `/events`, etc. com caminhos relativos; o CloudFront encaminha `/tracks*`, `/events*`, `/login*`, `/profile*`, `/user*` e `/admin*` para o HTTP API.
* **Formato de Dados:** `application/json`
* **CORS:** liberado para qualquer origem, com os cabeçalhos `Content-Type` e `Authorization` (usado no desenvolvimento local; em produção o front está na mesma origem).
* **Fotos:** em produção ficam no bucket de fotos (S3), servidas pelo CloudFront em `/photos/...`.

### Autenticação

O login é feito com o Google. O front envia o ID Token do Google para `POST /login` e recebe um **JWT próprio da aplicação** (HS256, válido por 24 horas). As rotas protegidas exigem esse token:

```
Authorization: Bearer <token>
```

O token é validado pelo Lambda Authorizer (`aws-sam/authorizer`), presente nos dois deploys:

* **SAM (local, REST API):** token ausente ou inválido → `401`. O contexto do usuário chega às Lambdas em `requestContext.authorizer`.
* **Pulumi (produção, HTTP API):** token ausente → `401`; token inválido ou expirado → `403 {"message": "Forbidden"}`. O contexto chega em `requestContext.authorizer.lambda`.

As Lambdas leem os dois formatos. O contexto traz `userId`, `email`, `name` e `role` (`user` ou `admin`). O papel `admin` é verificado dentro das Lambdas de `/admin`. O usuário nunca é lido do corpo da requisição: ele sempre vem do token.

Toda operação de escrita, o login e a moderação gravam um registro na tabela `activities` (RF07), consultado por `GET /users/history`. Se esse registro falhar, a operação principal continua valendo.

### Códigos de Status HTTP

| Código | Descrição |
| ----- | ----- |
| `200 OK` | Requisição processada com sucesso. |
| `201 Created` | Recurso criado com sucesso. |
| `400 Bad Request` | Dados inválidos, campo obrigatório ausente ou JSON inválido. |
| `401 Unauthorized` | Token ausente, inválido ou expirado. |
| `403 Forbidden` | Usuário autenticado sem permissão (não é o dono do recurso nem admin). No HTTP API, também token inválido. |
| `404 Not Found` | Recurso não encontrado. |
| `409 Conflict` | Conflito de escrita simultânea; tente novamente. |
| `413 Payload Too Large` | Foto acima do limite de tamanho. |
| `500 Internal Server Error` | Erro interno na função Lambda (detalhes só no CloudWatch). |

Respostas de erro têm o formato `{"message": "<descrição em português>"}`.

## 2. Índice de Endpoints

| Domínio | Método | Endpoint | Autenticação | Descrição |
| ----- | ----- | ----- | ----- | ----- |
| **Auth** | `POST` | `/login` | Não | Troca o ID Token do Google pelo JWT da aplicação |
| **Perfil** | `GET` | `/profile` | Sim | Obtém o perfil do usuário autenticado |
| **Perfil** | `POST` | `/profile` | Sim | Atualiza nome, cidade e base (stance) |
| **Perfil** | `GET` | `/users/history` | Sim | Histórico de atividades e eventos de interesse |
| **Eventos** | `GET` | `/events` | Não | Lista e filtra eventos da agenda |
| **Eventos** | `POST` | `/events` | Sim | Cadastra um novo evento |
| **Eventos** | `PUT` | `/events/{id}` | Sim | Edita um evento (criador ou admin) |
| **Eventos** | `DELETE` | `/events/{id}` | Sim | Remove um evento (criador ou admin) |
| **Eventos** | `POST` | `/events/{id}/interest` | Sim | Marca ou desmarca interesse em um evento |
| **Pistas** | `GET` | `/tracks` | Não | Lista todas as pistas para o mapa |
| **Pistas** | `GET` | `/tracks/nearby` | Não | Lista pistas ordenadas pela distância |
| **Pistas** | `POST` | `/tracks` | Sim | Cadastra uma nova pista |
| **Pistas** | `GET` | `/tracks/{id}` | Não | Detalhes da pista, com avaliações e fotos |
| **Pistas** | `PUT` | `/tracks/{id}` | Sim | Edita uma pista (criador ou admin) |
| **Pistas** | `DELETE` | `/tracks/{id}` | Sim | Remove uma pista (criador ou admin) |
| **Pistas** | `POST` | `/tracks/{id}/ratings` | Sim | Avalia uma pista (uma avaliação por usuário) |
| **Pistas** | `DELETE` | `/tracks/{id}/ratings` | Sim | Remove a própria avaliação (admin: `?user_id=`) |
| **Pistas** | `POST` | `/tracks/{id}/photos` | Sim | Envia uma foto para a pista |
| **Pistas** | `DELETE` | `/tracks/{id}/photos/{photoId}` | Sim | Remove uma foto (quem enviou, criador da pista ou admin) |
| **Admin** | `GET` | `/admin/moderation` | Admin | Lista pistas pendentes de aprovação |
| **Admin** | `POST` | `/admin/moderation` | Admin | Aprova ou reprova uma pista |

## 3. Detalhamento dos Endpoints

### 3.1. Autenticação e Perfil

#### `POST /login`

Valida o ID Token do Google (emissor, Client ID e e-mail verificado), cria o usuário na primeira entrada e devolve o JWT da aplicação.

* **Função Lambda:** `LoginFunction`
* **Tabela DynamoDB:** `users`

**Corpo da Requisição:**

```json
{
  "credential": "<ID Token devolvido pelo botão de login do Google>"
}
```

**Resposta (`200 OK`):**

```json
{
  "message": "Autenticação realizada com sucesso.",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": "112233445566778899",
    "email": "skatista@gmail.com",
    "name": "Bia Coan",
    "picture": "https://lh3.googleusercontent.com/...",
    "city": "",
    "role": "user",
    "created_at": 1764790000
  }
}
```

**Erros:** `400` sem `credential`; `401` token do Google inválido, expirado ou de outro Client ID; `500` se o `JWT_SECRET` não estiver configurado.

#### `GET /profile`

Retorna o perfil do usuário autenticado.

* **Função Lambda:** `GetProfileFunction`
* **Tabela DynamoDB:** `users`

**Resposta (`200 OK`):**

```json
{
  "id": "112233445566778899",
  "email": "skatista@gmail.com",
  "name": "Bia Coan",
  "picture": "https://lh3.googleusercontent.com/...",
  "city": "São José - SC",
  "stance": "goofy",
  "role": "user",
  "created_at": 1764790000
}
```

**Erros:** `404` perfil não encontrado.

#### `POST /profile`

Atualiza o perfil do usuário autenticado (RF24). O usuário precisa já existir (é criado no primeiro login).

* **Função Lambda:** `UpdateProfileFunction`
* **Tabela DynamoDB:** `users`

**Corpo da Requisição:**

```json
{
  "name": "Bia Coan",
  "city": "São José - SC",
  "stance": "regular"
}
```

| Campo | Obrigatório | Regra |
| --- | --- | --- |
| `name` | Sim | Texto não vazio |
| `city` | Não | Texto; ausente vira `""` |
| `stance` | Não | `regular` ou `goofy` (padrão `goofy`) |
| `picture` | Não | Ausente: mantém a foto. `""`: remove. Imagem `data:image/...;base64` (JPEG, PNG ou WEBP, até 2 MB): vai para o bucket de fotos e é servida em `/photos/users/...` (sem bucket, fica no item, até 150 KB). URL `http(s)` também é aceita |

O `name` é limitado a 80 caracteres.

**Resposta (`200 OK`):**

```json
{
  "message": "Perfil atualizado com sucesso.",
  "user": { "id": "112233445566778899", "name": "Bia Coan", "city": "São José - SC", "stance": "regular", "picture": "/photos/users/1122.../a1b2.jpg", "...": "..." },
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

O `token` é um JWT novo, com o nome atualizado. O front passa a usá-lo no lugar do anterior, para o nome novo aparecer nas próximas avaliações e eventos.

**Erros:** `400` campo ou foto inválida; `404` usuário não existe; `413` foto grande demais.

#### `GET /users/history`

Retorna as últimas 100 operações do usuário (mais recentes primeiro) e os eventos em que ele marcou interesse.

* **Função Lambda:** `GetUserHistoryFunction`
* **Tabelas DynamoDB:** `activities`, `users`, `events`

**Resposta (`200 OK`):**

```json
{
  "history": [
    {
      "id": "01764790000#5b1c...",
      "action": "track_created",
      "title": "Skatepark Beira-Mar",
      "details": "Street • Av. Beira-Mar, São José",
      "created_at": 1764790000
    }
  ],
  "interestedEvents": [
    { "id": "e1", "name": "Campeonato Regional", "date": "2026-12-15", "location": "Pista Beira-Mar", "...": "..." }
  ]
}
```

Valores de `action`: `account_created`, `login`, `profile_updated`, `track_created`, `track_updated`, `track_deleted`, `track_moderated` (admin), `photo_added`, `photo_deleted`, `rating_saved`, `rating_deleted`, `event_created`, `event_updated`, `event_deleted`, `interest_added`, `interest_removed`.

**Erros:** `404` usuário não encontrado.

### 3.2. Eventos e Agenda

#### `GET /events`

Lista os eventos da agenda, ordenados por data.

A rota é pública. Para proteger os dados dos usuários (RNF06), quem tem interesse em cada evento só aparece para quem manda um token válido em `Authorization: Bearer <token>`. Sem token, ou com token inválido, `interested_users` vem vazio e só a contagem (`interested_count`) é informada.

* **Função Lambda:** `GetEventsFunction`
* **Tabelas DynamoDB:** `events`, `users`

**Query Parameters (opcionais):**

* `location` ou `city` (string): mantém eventos cujo local contém o texto (sem diferenciar maiúsculas).
* `date` (string `YYYY-MM-DD`): mantém eventos dessa data exata.
* `type` (string): mantém eventos desse tipo (sem diferenciar maiúsculas). Eventos antigos, sem tipo, contam como `Outro`.

**Resposta (`200 OK`):**

```json
{
  "events": [
    {
      "id": "8f0c...",
      "name": "Campeonato Regional",
      "description": "Etapa classificatória aberta ao público.",
      "date": "2026-12-15",
      "location": "Pista Beira-Mar de São José",
      "track_id": "",
      "type": "Campeonato",
      "organizer": "Associação de Skate de São José",
      "lat": -27.5956,
      "lng": -48.6191,
      "created_by": "112233445566778899",
      "interested_users": [ { "id": "998877", "name": "Ana", "picture": "https://..." } ],
      "interested_count": 1
    }
  ],
  "count": 1
}
```

#### `POST /events`

Cadastra um evento. O `id` é gerado no servidor e o criador vem do token.

* **Função Lambda:** `CreateEventFunction`
* **Tabela DynamoDB:** `events`

**Corpo da Requisição:**

```json
{
  "name": "Best Trick Beira-Mar",
  "date": "2026-12-20",
  "location": "Pista Beira-Mar de São José",
  "description": "Best trick no corrimão, todas as categorias.",
  "type": "Best Trick",
  "organizer": "Loja Skate SJ",
  "track_id": "",
  "lat": -27.5956,
  "lng": -48.6191
}
```

| Campo | Obrigatório | Regra |
| --- | --- | --- |
| `name` | Sim | Texto não vazio (`title` também é aceito) |
| `type` | Não | Um de `Campeonato`, `Best Trick`, `Sessão / Jam`, `Aula / Workshop`, `Exibição`, `Outro` (sem diferenciar maiúsculas); vazio vira `Outro`; outro valor → `400` |
| `organizer` | Não | Texto de até 120 caracteres; vazio usa o nome do usuário logado |
| `date`, `location`, `description`, `track_id` | Não | Texto |
| `lat`, `lng` | Não | Números |

**Resposta (`201 Created`):** o evento criado.

```json
{
  "id": "8f0c...",
  "name": "Best Trick Beira-Mar",
  "description": "Best trick no corrimão, todas as categorias.",
  "date": "2026-12-20",
  "location": "Pista Beira-Mar de São José",
  "track_id": "",
  "type": "Best Trick",
  "organizer": "Loja Skate SJ",
  "lat": -27.5956,
  "lng": -48.6191,
  "created_by": "112233445566778899",
  "interested_users": [],
  "created_at": 1764790000
}
```

#### `PUT /events/{id}`

Edita um evento. Só o criador ou um admin. Os campos de texto enviados **substituem** os atuais (um campo omitido vira texto vazio), então envie o evento completo.

* **Função Lambda:** `UpdateEventFunction`
* **Tabela DynamoDB:** `events`

**Corpo da Requisição:** os mesmos campos de `POST /events` (`name` obrigatório). Aqui o `organizer` vazio fica vazio, e o `type` vazio vira `Outro`.

**Resposta (`200 OK`):**

```json
{ "message": "Evento atualizado com sucesso.", "event": { "id": "8f0c...", "name": "...", "...": "..." } }
```

**Erros:** `403` evento de outro usuário; `404` evento não encontrado.

#### `DELETE /events/{id}`

Remove um evento. Só o criador ou um admin.

* **Função Lambda:** `DeleteEventFunction`
* **Tabela DynamoDB:** `events`

**Resposta (`200 OK`):** `{"message": "Evento removido com sucesso."}`

**Erros:** `403` evento de outro usuário; `404` evento não encontrado.

#### `POST /events/{id}/interest`

Alterna (*toggle*) o interesse do usuário autenticado. Quem tem interesse recebe os lembretes por e-mail (seção 4). Sem corpo.

* **Função Lambda:** `ToggleEventInterestFunction`
* **Tabela DynamoDB:** `events`

**Resposta (`200 OK`):**

```json
{ "message": "Interesse registrado.", "interested": true }
```

Na segunda chamada: `{"message": "Interesse removido.", "interested": false}`.

**Erros:** `404` evento não encontrado.

### 3.3. Pistas (Mapa, Avaliações e Fotos)

#### `GET /tracks`

Lista todas as pistas, com fotos e avaliações.

* **Função Lambda:** `GetTracksFunction`
* **Tabela DynamoDB:** `tracks`

**Resposta (`200 OK`):**

```json
{
  "tracks": [
    {
      "id": "3c9e...",
      "name": "Skatepark Beira-Mar",
      "type": "Park",
      "address": "Av. Beira-Mar, São José - SC",
      "lat": -27.5956,
      "lng": -48.6191,
      "structures": ["Corrimão", "Bowl", "Iluminação"],
      "created_by": "112233445566778899",
      "created_at": 1764790000,
      "photos": [ { "id": "a1b2...", "url": "/photos/tracks/3c9e.../a1b2....jpg", "user_id": "112233445566778899", "created_at": 1764790100 } ],
      "ratings": [ { "user_id": "998877", "user_name": "Ana", "rating": 5, "comment": "Piso liso", "created_at": 1764790200 } ]
    }
  ]
}
```

#### `GET /tracks/nearby`

Lista as pistas ordenadas pela distância até um ponto. Não há raio: todas voltam, da mais próxima para a mais distante.

* **Função Lambda:** `GetNearbyTracksFunction`
* **Tabela DynamoDB:** `tracks`

**Query Parameters (opcionais):** `lat` e `lng`. Sem eles, usa a Beira-Mar de São José (`-27.5956`, `-48.6191`).

**Resposta (`200 OK`):**

```json
{
  "nearbyTracks": [
    { "id": "3c9e...", "name": "Skatepark Beira-Mar", "address": "Av. Beira-Mar, São José - SC", "lat": -27.5956, "lng": -48.6191, "type": "Park", "distanceKm": 0.0 }
  ]
}
```

Com a tabela vazia, a rota devolve duas pistas de exemplo.

#### `POST /tracks`

Cadastra uma pista. O `id` é gerado no servidor e o criador vem do token. A foto é enviada depois, por `POST /tracks/{id}/photos`.

* **Função Lambda:** `CreateTrackFunction`
* **Tabela DynamoDB:** `tracks`

**Corpo da Requisição:**

```json
{
  "name": "Skatepark Beira-Mar",
  "type": "Park",
  "address": "Av. Beira-Mar, São José - SC",
  "structures": ["Corrimão", "Bowl", "Iluminação"],
  "lat": -27.5956,
  "lng": -48.6191
}
```

| Campo | Obrigatório | Padrão / regra |
| --- | --- | --- |
| `name` | Sim | Texto não vazio |
| `type` | Não | `Street` |
| `address` | Não | `Grande Florianópolis` |
| `lat` | Não | `-27.5956`; entre -90 e 90 |
| `lng` | Não | `-48.6191`; entre -180 e 180 |
| `structures` | Não | Lista com itens de: `Corrimão`, `Escada`, `Caixote`, `Banco`, `Gap`, `Funbox`, `Mini ramp`, `Half-pipe`, `Bowl`, `Quarter`, `Iluminação`, `Cobertura`, `Banheiro`, `Bebedouro`, `Estacionamento`. Repetidos são removidos; item fora da lista → `400`. Padrão `[]` |

**Resposta (`201 Created`):**

```json
{ "message": "Pista cadastrada com sucesso!", "track": { "id": "3c9e...", "name": "Skatepark Beira-Mar", "...": "..." } }
```

**Erros:** `400` nome ausente, coordenada inválida ou estrutura fora da lista.

#### `GET /tracks/{id}`

Retorna a pista completa, no mesmo formato de um item de `GET /tracks` (com `photos` e `ratings`).

* **Função Lambda:** `GetTrackDetailsFunction`
* **Tabela DynamoDB:** `tracks`

**Erros:** `404` pista não encontrada.

#### `PUT /tracks/{id}`

Edita nome, tipo, endereço e (opcionalmente) as coordenadas. Só o criador ou um admin.

* **Função Lambda:** `UpdateTrackFunction`
* **Tabela DynamoDB:** `tracks`

**Corpo da Requisição:**

```json
{ "name": "Skatepark Beira-Mar", "type": "Park", "address": "Av. Beira-Mar, São José", "structures": ["Bowl"], "lat": -27.59, "lng": -48.61 }
```

O `structures` enviado substitui a lista atual (ausente vira `[]`), então envie a lista completa.

**Resposta (`200 OK`):** `{"message": "Pista atualizada com sucesso.", "track": { ... }}`

**Erros:** `400` nome ausente ou coordenada inválida; `403` pista de outro usuário; `404` pista não encontrada.

#### `DELETE /tracks/{id}`

Remove a pista. Só o criador ou um admin.

* **Função Lambda:** `DeleteTrackFunction`
* **Tabela DynamoDB:** `tracks`

**Resposta (`200 OK`):** `{"message": "Pista removida com sucesso!", "id": "3c9e..."}`

**Erros:** `403` pista de outro usuário; `404` pista não encontrada.

#### `POST /tracks/{id}/ratings`

Registra a avaliação do usuário. Cada usuário tem uma avaliação ativa por pista: enviar de novo substitui a anterior. As avaliações ficam no item da pista (`ratings`) e voltam em `GET /tracks/{id}`.

* **Função Lambda:** `RateTrackFunction`
* **Tabela DynamoDB:** `tracks`

**Corpo da Requisição:**

```json
{
  "rating": 5,
  "comment": "Excelente conservação e ótimo acesso!",
  "image_url": "/photos/tracks/3c9e.../a1b2....jpg"
}
```

`rating` é obrigatório (inteiro de 1 a 5). `image_url` é opcional e deve ser uma URL `http(s)` ou um caminho `/photos/...` devolvido por `POST /tracks/{id}/photos`. O nome do autor (`user_name`) vem do token.

**Resposta (`200 OK`):**

```json
{
  "message": "Avaliação registrada com sucesso.",
  "updated": false,
  "rating": { "user_id": "112233445566778899", "user_name": "Bia Coan", "rating": 5, "comment": "...", "created_at": 1764790000 },
  "ratingsCount": 3,
  "average": 4.33
}
```

**Erros:** `400` nota inválida; `404` pista não encontrada; `409` conflito com outra avaliação simultânea.

#### `DELETE /tracks/{id}/ratings`

Remove a avaliação do próprio usuário. Um admin pode remover a de outra pessoa com `?user_id=<id>`.

* **Função Lambda:** `DeleteTrackRatingFunction`
* **Tabela DynamoDB:** `tracks`

**Resposta (`200 OK`):** `{"message": "Avaliação removida com sucesso.", "ratingsCount": 2, "average": 4.0}`

**Erros:** `403` usuário comum tentando remover avaliação alheia; `404` pista ou avaliação não encontrada.

#### `POST /tracks/{id}/photos`

Envia uma foto para a galeria da pista. Em produção a imagem vai para o bucket de fotos (S3) e é servida pelo CloudFront em `/photos/...`. Sem bucket configurado (ambiente local), a imagem fica gravada no próprio item da pista, limitada a 300 KB.

* **Função Lambda:** `UploadTrackPhotoFunction`
* **Tabela DynamoDB:** `tracks` (atributo `photos`) · **Bucket:** variável `PHOTOS_BUCKET`

**Corpo da Requisição:**

```json
{ "image": "data:image/jpeg;base64,/9j/4AAQSkZJRg..." }
```

Aceita JPEG, PNG, WEBP e GIF, até 5 MB. Também aceita `photo_url` com uma URL `http(s)`.

**Resposta (`201 Created`):**

```json
{
  "message": "Foto adicionada com sucesso.",
  "photo": { "id": "a1b2...", "url": "/photos/tracks/3c9e.../a1b2....jpg", "user_id": "112233445566778899", "created_at": 1764790100 },
  "photosCount": 4
}
```

**Erros:** `400` imagem inválida; `404` pista não encontrada; `413` imagem grande demais.

#### `DELETE /tracks/{id}/photos/{photoId}`

Remove a foto da galeria e o arquivo do bucket. Permitido para quem enviou a foto, o criador da pista ou um admin.

* **Função Lambda:** `DeleteTrackPhotoFunction`
* **Tabela DynamoDB:** `tracks` · **Bucket:** `PHOTOS_BUCKET`

**Resposta (`200 OK`):** `{"message": "Foto removida com sucesso.", "id": "a1b2..."}`

**Erros:** `403` sem permissão; `404` pista ou foto não encontrada; `409` conflito com outra alteração simultânea.

### 3.4. Administração e Moderação

As duas rotas exigem `role = "admin"` no token; um usuário comum recebe `403`.

#### `GET /admin/moderation`

Lista as pistas ainda não aprovadas (sem o campo `approved` ou com `approved = false`).

* **Função Lambda:** `GetModerationItemsFunction`
* **Tabela DynamoDB:** `tracks`

**Resposta (`200 OK`):** uma lista de pistas, no mesmo formato de `GET /tracks`.

```json
[
  { "id": "3c9e...", "name": "Skatepark Beira-Mar", "created_by": "112233445566778899", "...": "..." }
]
```

#### `POST /admin/moderation`

Aprova ou reprova uma pista e registra quem moderou.

* **Função Lambda:** `ModerateContentFunction`
* **Tabela DynamoDB:** `tracks`

**Corpo da Requisição:**

```json
{ "track_id": "3c9e...", "approved": true }
```

`track_id` é obrigatório (`id` também é aceito). `approved` deve ser booleano; o padrão é `true`.

**Resposta (`200 OK`):**

```json
{
  "message": "Status de moderação atualizado.",
  "track": { "id": "3c9e...", "approved": true, "moderated_by": "<id do admin>", "moderated_at": 1764790300, "...": "..." }
}
```

**Erros:** `400` campo inválido; `404` pista não encontrada.

## 4. Processos Assíncronos (Workers)

### Envio de Notificações de Eventos (`SendNotificationsFunction`)

* **Gatilho:** Amazon EventBridge (agendamento cron)
* **Expressão Cron:** `cron(0 12 * * ? *)`, todo dia às **09:00 (horário de Brasília, UTC-3)**
* **Timeout:** 120 segundos
* **Tabelas DynamoDB:** `events`, `users`, `notifications`
* **Comportamento:** procura eventos que acontecem daqui a 7 dias ou 1 dia (`REMINDER_DAYS_BEFORE = "7,1"`) e envia um e-mail, via SMTP (`SMTP_USER`, `SMTP_PASSWORD`), para cada usuário que marcou interesse com `POST /events/{id}/interest`. Cada envio é registrado na tabela `notifications`, o que evita lembretes repetidos. Com `DRY_RUN=true`, só registra no log, sem enviar.