# Documentação da API RESTful

Esta documentação descreve os endpoints, parâmetros, esquemas de dados e rotinas da API Serverless construída com **AWS API Gateway**, **AWS Lambda** e **Amazon DynamoDB**.

## 1. Informações Gerais

* **URL Base (Local / SAM):** `http://127.0.0.1:3000`

* **URL Base (Produção):** `https://{api-id}.execute-api.sa-east-1.amazonaws.com/{stage}`

* **Formato de Dados:** `application/json`

* **CORS:** Habilitado para todas as origens (`*`), métodos (`*`) e cabeçalhos `Content-Type, Authorization`.

### Autenticação

As rotas protegidas exigem o envio de um token JWT/Bearer obtido através do endpoint `POST /login`:

```
Authorization: Bearer <seu_token_de_acesso>

```

### Códigos de Status HTTP Padrão

| Código | Descrição | 
| ----- | ----- | 
| `200 OK` | Requisição processada com sucesso. | 
| `201 Created` | Recurso criado com sucesso. | 
| `204 No Content` | Recurso removido com sucesso (sem corpo de resposta). | 
| `400 Bad Request` | Dados inválidos ou campos obrigatórios ausentes na requisição. | 
| `401 Unauthorized` | Token ausente, inválido ou expirado. | 
| `403 Forbidden` | Usuário autenticado não possui permissão (ex: rotas `/admin`). | 
| `404 Not Found` | Recurso solicitado não encontrado. | 
| `500 Internal Server Error` | Erro interno no processamento da função Lambda. | 

## 2. Índice de Endpoints

| Domínio | Método | Endpoint | Autenticação | Descrição | 
| ----- | ----- | ----- | ----- | ----- | 
| **Auth** | `POST` | `/login` | Não | Autentica o usuário no sistema | 
| **Perfil** | `GET` | `/profile` | Sim | Obtém dados do perfil autenticado | 
| **Perfil** | `POST` | `/profile` | Sim | Cria ou atualiza o perfil do usuário | 
| **Perfil** | `GET` | `/users/history` | Sim | Consulta o histórico pessoal do usuário | 
| **Eventos** | `GET` | `/events` | Não | Lista e filtra eventos da agenda | 
| **Eventos** | `POST` | `/events` | Sim | Cadastra um novo evento | 
| **Eventos** | `PUT` | `/events/{id}` | Sim | Edita um evento existente | 
| **Eventos** | `DELETE` | `/events/{id}` | Sim | Remove um evento | 
| **Eventos** | `POST` | `/events/{id}/interest` | Sim | Marca ou desmarca interesse em um evento | 
| **Pistas** | `GET` | `/tracks` | Não | Lista todas as pistas para o mapa | 
| **Pistas** | `GET` | `/tracks/nearby` | Não | Busca pistas próximas por geolocalização | 
| **Pistas** | `POST` | `/tracks` | Sim | Cadastra uma nova pista | 
| **Pistas** | `GET` | `/tracks/{id}` | Não | Exibe detalhes de uma pista específica | 
| **Pistas** | `POST` | `/tracks/{id}/ratings` | Sim | Avalia uma pista | 
| **Pistas** | `POST` | `/tracks/{id}/photos` | Sim | Envia foto para uma pista | 
| **Admin** | `GET` | `/admin/moderation` | Admin | Lista itens pendentes de moderação | 
| **Admin** | `POST` | `/admin/moderation` | Admin | Aprova ou rejeita conteúdo moderado | 

## 3. Detalhamento dos Endpoints

### 3.1. Autenticação e Perfil

#### `POST /login`

Autentica um usuário e retorna suas credenciais de sessão.

* **Função Lambda:** `LoginFunction` (`nodejs24.x`)

* **Tabela DynamoDB:** `users`

**Corpo da Requisição (`application/json`):**

```
{
  "email": "usuario@exemplo.com",
  "password": "senha_secreta"
}

```

**Resposta (`200 OK`):**

```
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": "usr_123456",
    "name": "João Silva",
    "email": "usuario@exemplo.com",
    "role": "user"
  }
}

```

#### `GET /profile`

Retorna os dados do perfil do usuário autenticado.

* **Função Lambda:** `GetProfileFunction` (`python3.11`)

* **Tabela DynamoDB:** `users`

* **Headers:** `Authorization: Bearer <token>`

**Resposta (`200 OK`):**

```
{
  "id": "usr_123456",
  "name": "João Silva",
  "email": "usuario@exemplo.com",
  "bio": "Apaixonado por pistas e eventos.",
  "city": "São Paulo",
  "created_at": "2026-01-15T10:30:00Z"
}

```

#### `POST /profile`

Cria ou atualiza as informações do perfil do usuário autenticado.

* **Função Lambda:** `UpdateProfileFunction` (`python3.11`)

* **Tabela DynamoDB:** `users`

* **Headers:** `Authorization: Bearer <token>`

**Corpo da Requisição (`application/json`):**

```
{
  "name": "João Silva",
  "bio": "Novo texto de biografia",
  "city": "Curitiba"
}

```

**Resposta (`200 OK`):**

```
{
  "message": "Perfil atualizado com sucesso.",
  "profile": {
    "id": "usr_123456",
    "name": "João Silva",
    "bio": "Novo texto de biografia",
    "city": "Curitiba"
  }
}

```

#### `GET /users/history`

Retorna o histórico pessoal de atividades do usuário (eventos marcados com interesse, pistas avaliadas, etc.).

* **Função Lambda:** `GetUserHistoryFunction` (`python3.11`)

* **Tabela DynamoDB:** `users`

* **Headers:** `Authorization: Bearer <token>`

**Resposta (`200 OK`):**

```
{
  "user_id": "usr_123456",
  "interested_events": [
    {
      "event_id": "evt_789",
      "title": "Campeonato Regional",
      "date": "2026-12-15T14:00:00Z"
    }
  ],
  "rated_tracks": [
    {
      "track_id": "trk_456",
      "name": "Pista Municipal",
      "rating": 5
    }
  ]
}

```

### 3.2. Eventos e Agenda

#### `GET /events`

Consulta e filtra a agenda de eventos cadastrados.

* **Função Lambda:** `GetEventsFunction` (`python3.11`)

* **Tabela DynamoDB:** `events`

**Query Parameters (Opcionais):**

* `date` (string): Filtra eventos a partir de uma data (`YYYY-MM-DD`).

* `city` (string): Filtra por cidade.

* `category` (string): Filtra por categoria do evento.

**Resposta (`200 OK`):**

```
{
  "items": [
    {
      "id": "evt_789",
      "title": "Campeonato Regional",
      "description": "Etapa classificatória aberta ao público.",
      "date": "2026-12-15T14:00:00Z",
      "location": "Parque da Cidade, São Paulo - SP",
      "track_id": "trk_456",
      "interested_count": 42
    }
  ]
}

```

#### `POST /events`

Cadastra um novo evento na agenda.

* **Função Lambda:** `CreateEventFunction` (`python3.11`)

* **Tabela DynamoDB:** `events`

* **Headers:** `Authorization: Bearer <token>`

**Corpo da Requisição (`application/json`):**

```
{
  "title": "Encontro Noturno",
  "description": "Sessão livre com iluminação.",
  "date": "2026-12-20T19:00:00Z",
  "location": "Pista Central",
  "track_id": "trk_456"
}

```

**Resposta (`201 Created`):**

```
{
  "id": "evt_790",
  "title": "Encontro Noturno",
  "status": "pending_moderation"
}

```

#### `PUT /events/{id}`

Edita os dados de um evento existente.

* **Função Lambda:** `UpdateEventFunction` (`python3.11`)

* **Tabela DynamoDB:** `events`

* **Headers:** `Authorization: Bearer <token>`

* **Path Parameters:** `id` (ID do evento)

**Corpo da Requisição (`application/json`):**

```
{
  "title": "Encontro Noturno - Edição Especial",
  "date": "2026-12-20T20:00:00Z"
}

```

**Resposta (`200 OK`):**

```
{
  "message": "Evento atualizado com sucesso.",
  "id": "evt_790"
}

```

#### `DELETE /events/{id}`

Remove um evento da agenda.

* **Função Lambda:** `DeleteEventFunction` (`python3.11`)

* **Tabela DynamoDB:** `events`

* **Headers:** `Authorization: Bearer <token>`

* **Path Parameters:** `id` (ID do evento)

**Resposta (`200 OK`):**

```
{
  "message": "Evento removido com sucesso."
}

```

#### `POST /events/{id}/interest`

Alterna (*toggle*) o interesse do usuário autenticado em um evento. Usuários interessados recebem notificações automáticas antes do evento.

* **Função Lambda:** `ToggleEventInterestFunction` (`python3.11`)

* **Tabela DynamoDB:** `events`

* **Headers:** `Authorization: Bearer <token>`

* **Path Parameters:** `id` (ID do evento)

**Resposta (`200 OK`):**

```
{
  "event_id": "evt_789",
  "interested": true,
  "interested_count": 43
}

```

### 3.3. Pistas (Mapa, Avaliações e Fotos)

#### `GET /tracks`

Retorna a lista de pistas cadastradas para exibição no mapa.

* **Função Lambda:** `GetTracksFunction` (`python3.11`)

* **Tabela DynamoDB:** `tracks`

**Resposta (`200 OK`):**

```
{
  "items": [
    {
      "id": "trk_456",
      "name": "Pista Municipal",
      "latitude": -23.55052,
      "longitude": -46.633308,
      "average_rating": 4.8
    }
  ]
}

```

#### `GET /tracks/nearby`

Busca pistas próximas a uma coordenada geográfica.

* **Função Lambda:** `GetNearbyTracksFunction` (`python3.11`)

* **Tabela DynamoDB:** `tracks`

**Query Parameters:**

* `lat` (number, obrigatório): Latitude do usuário.

* `lng` (number, obrigatório): Longitude do usuário.

* `radius` (number, opcional): Raio de busca em quilômetros (ex: `10`).

**Resposta (`200 OK`):**

```
{
  "items": [
    {
      "id": "trk_456",
      "name": "Pista Municipal",
      "distance_km": 2.4,
      "latitude": -23.55052,
      "longitude": -46.633308
    }
  ]
}

```

#### `POST /tracks`

Cadastra uma nova pista no sistema.

* **Função Lambda:** `CreateTrackFunction` (`python3.11`)

* **Tabela DynamoDB:** `tracks`

* **Headers:** `Authorization: Bearer <token>`

**Corpo da Requisição (`application/json`):**

```
{
  "name": "Pista Parque Sul",
  "description": "Pista asfaltada com curvas técnicas.",
  "address": "Av. das Nações, 1000",
  "latitude": -23.587416,
  "longitude": -46.657634
}

```

**Resposta (`201 Created`):**

```
{
  "id": "trk_457",
  "name": "Pista Parque Sul",
  "status": "pending_moderation"
}

```

#### `GET /tracks/{id}`

Retorna os detalhes completos de uma pista específica, incluindo média de avaliações e fotos.

* **Função Lambda:** `GetTrackDetailsFunction` (`python3.11`)

* **Tabela DynamoDB:** `tracks`

* **Path Parameters:** `id` (ID da pista)

**Resposta (`200 OK`):**

```
{
  "id": "trk_456",
  "name": "Pista Municipal",
  "description": "Pista completa com área de descanso.",
  "address": "Rua do Esporte, 200",
  "latitude": -23.55052,
  "longitude": -46.633308,
  "average_rating": 4.8,
  "ratings_count": 15,
  "photos": [
    "https://s3.sa-east-1.amazonaws.com/bucket/trk_456_1.jpg"
  ]
}

```

#### `POST /tracks/{id}/ratings`

Envia uma avaliação para uma pista específica.

* **Função Lambda:** `RateTrackFunction` (`python3.11`)

* **Tabela DynamoDB:** `track_ratings`

* **Headers:** `Authorization: Bearer <token>`

* **Path Parameters:** `id` (ID da pista)

**Corpo da Requisição (`application/json`):**

```
{
  "rating": 5,
  "comment": "Excelente conservação e ótimo acesso!"
}

```

**Resposta (`201 Created`):**

```
{
  "id": "rat_991",
  "track_id": "trk_456",
  "rating": 5,
  "comment": "Excelente conservação e ótimo acesso!"
}

```

#### `POST /tracks/{id}/photos`

Envia uma foto para a galeria da pista.

* **Função Lambda:** `UploadTrackPhotoFunction` (`python3.11`)

* **Tabela DynamoDB:** `track_photos`

* **Headers:** `Authorization: Bearer <token>`

* **Path Parameters:** `id` (ID da pista)

**Corpo da Requisição (`application/json`):**

```
{
  "image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg...",
  "caption": "Vista da reta principal"
}

```

**Resposta (`201 Created`):**

```
{
  "id": "pho_301",
  "track_id": "trk_456",
  "status": "pending_moderation"
}

```

### 3.4. Administração e Moderação

#### `GET /admin/moderation`

Lista todos os conteúdos (pistas, eventos ou fotos) aguardando aprovação administrativa.

* **Função Lambda:** `GetModerationItemsFunction` (`python3.11`)

* **Tabela DynamoDB:** `moderation`

* **Headers:** `Authorization: Bearer <token>` (Perfil Administrador)

**Resposta (`200 OK`):**

```
{
  "pending_items": [
    {
      "moderation_id": "mod_101",
      "resource_type": "track",
      "resource_id": "trk_457",
      "submitted_by": "usr_123456",
      "created_at": "2026-12-02T18:00:00Z"
    }
  ]
}

```

#### `POST /admin/moderation`

Aprova ou rejeita um item da fila de moderação.

* **Função Lambda:** `ModerateContentFunction` (`python3.11`)

* **Tabela DynamoDB:** `moderation`

* **Headers:** `Authorization: Bearer <token>` (Perfil Administrador)

**Corpo da Requisição (`application/json`):**

```
{
  "moderation_id": "mod_101",
  "action": "approve",
  "reason": "Dados verificados e aprovados."
}

```

*(Valores aceitos para `action`: `"approve"` ou `"reject"`)*

**Resposta (`200 OK`):**

```
{
  "moderation_id": "mod_101",
  "status": "approved"
}

```

## 4. Processos Assíncronos (Workers)

### Envio de Notificações de Eventos (`SendNotificationsFunction`)

* **Gatilho:** Amazon EventBridge (Agendamento Cron)

* **Expressão Cron:** `cron(0 12 * * ? *)` — Executa diariamente às **09:00 (Horário de Brasília / UTC-3)**.

* **Timeout:** `120 segundos`

* **Tabelas DynamoDB Utilizadas:** `events`, `users`, `notifications`

* **Comportamento:** Verifica eventos agendados para ocorrerem dentro da janela configurada em `REMINDER_DAYS_BEFORE` (**7 dias** e **1 dia** antes da data do evento) e dispara notificações para todos os usuários que marcaram interesse via `POST /events/{id}/interest`.