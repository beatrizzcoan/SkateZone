# SkateZone — Como executar o projeto

## Visão geral

O SkateZone roda de dois jeitos: **localmente**, com o AWS SAM e um DynamoDB em Docker, para desenvolver e testar; e **em produção**, na AWS, publicado pelo Pulumi a cada push na `main`. O front (React + Vite) é o mesmo nos dois casos e conversa com a API só por HTTP, com o token JWT no cabeçalho `Authorization`.

| Pasta | O que tem |
| --- | --- |
| `aws-sam/` | As Lambdas em Python (uma pasta por rota), o `template.yaml` do SAM, o `docker-compose.yaml` do DynamoDB local, o `seed.py` e os testes em `tests/` |
| `pulumi/` | A infraestrutura de produção em `__main__.py`: tabelas, Lambdas, API, authorizer, buckets e CloudFront |
| `pulumi/web-react/` | O front em React + Vite (`src/`), com os testes em `*.test.js` |
| `docs/` | Requisitos, regras de negócio, casos de uso e a documentação da API (`API_DOCS.md`) |
| `.github/workflows/` | A pipeline de CI/CD (`pipeline.yml`) e o workflow manual para desmontar a produção (`destroy.yml`) |

```mermaid
flowchart LR
    nav["Navegador (React)"] --> cf[CloudFront]
    cf --> site["S3: site<br/>HTML, JS e CSS"]
    cf --> fotos["S3: fotos<br/>/photos/*"]
    cf --> api[HTTP API]
    api -- valida o token --> auth[Authorizer JWT]
    api -- rota liberada --> lambdas["Lambdas<br/>uma por rota"]
    lambdas --> fotos
    lambdas --> ddb["DynamoDB<br/>users, tracks, events,<br/>notifications, activities"]
    lembretes["Lembretes<br/>diário, por e-mail"] --> ddb
```

O CloudFront serve o site e as fotos direto do S3 e repassa `/tracks`, `/events`, `/login`, `/profile`, `/users` e `/admin` para o HTTP API. Nas rotas protegidas, o authorizer valida o JWT antes de a Lambda rodar.

## Pré-requisitos

Para só rodar os testes bastam Python e Node. Para subir a API localmente, entram também Docker e AWS SAM CLI. O Pulumi só é necessário para conferir um deploy pelo seu computador.

| Ferramenta | Versão | Para quê | Como instalar no Windows |
| --- | --- | --- | --- |
| Git | qualquer recente | Clonar e enviar o código | `winget install Git.Git` |
| Python | 3.11 ou mais nova | Lambdas, testes do backend, `seed.py` | [python.org](https://www.python.org/downloads/) (marque "Add to PATH") |
| Node.js + npm | 22 (a mesma da pipeline) | Front e testes do front | `winget install OpenJS.NodeJS.LTS` |
| Docker Desktop | qualquer recente | DynamoDB local e as Lambdas no `sam local` | [docker.com](https://www.docker.com/products/docker-desktop/) |
| AWS SAM CLI | qualquer recente | Rodar a API localmente | `winget install Amazon.SAM-CLI` |
| AWS CLI | v2 | Consultar o DynamoDB local, credenciais | `winget install Amazon.AWSCLI` |
| Pulumi | 3.x | Conferir o deploy (opcional) | Script oficial, ver abaixo |

O Pulumi pelo `winget` pode ficar registrado sem o executável. O script oficial instala em `C:\Users\<você>\.pulumi\bin`:

```powershell
iex ((New-Object System.Net.WebClient).DownloadString('https://get.pulumi.com/install.ps1'))
```

Depois de instalar qualquer ferramenta, feche e abra o VS Code para o terminal enxergar o novo PATH.

No Linux ou no WSL, o `Makefile` instala tudo com `make install` e roda o ambiente com `make dev` (que usa `tmux`). No Windows nativo, use os comandos das seções abaixo.

## Executar localmente

O ambiente local usa três terminais: o DynamoDB em Docker, a API no `sam local` (porta 3000) e o front no Vite (porta 5173). Abra o Docker Desktop antes de começar. Os comandos são para o PowerShell, a partir da raiz do projeto.

1. **Suba o DynamoDB local e crie as tabelas** (terminal 1). O `docker-compose` cria `users`, `tracks`, `events`, `notifications` e `activities` e mostra `TABLE EVENTS CREATED` no log quando termina.

    ```powershell
    cd aws-sam
    docker compose up -d
    docker compose logs -f create-table
    ```

2. **Coloque dados de exemplo** (terminal 2). O `seed.py` grava três pistas e dois eventos no DynamoDB local.

    ```powershell
    cd aws-sam
    pip install boto3
    python seed.py
    ```

3. **Suba a API** (terminal 2). O `JwtSecret` pode ser qualquer texto longo, só para uso local; o `GoogleClientId` é o mesmo do front.

    ```powershell
    sam build
    sam local start-api --env-vars env.json --docker-network sam-local --parameter-overrides JwtSecret=segredo-local-bem-longo GoogleClientId=465644956863-hsvb00mn0j2d98bg0r1ma0d0v5b1fmlr.apps.googleusercontent.com
    ```

    A API fica em `http://127.0.0.1:3000`. Teste com `curl http://127.0.0.1:3000/tracks`: deve voltar a lista de pistas do seed.

4. **Suba o front** (terminal 3). A variável `VITE_API_BASE_URL` aponta o front para a API local.

    ```powershell
    cd pulumi/web-react
    npm install
    $env:VITE_API_BASE_URL = "http://127.0.0.1:3000"
    npm run dev
    ```

    Abra `http://localhost:5173`.

5. **Entre com o Google.** O login só funciona se `http://localhost:5173` estiver em "Origens JavaScript autorizadas" do Client ID no Google Cloud Console. Sem login dá para ver pistas e eventos, mas não cadastrar, avaliar ou marcar interesse.

Localmente não há bucket de fotos: as imagens ficam gravadas no próprio registro da pista, com limite de 300 KB (o front já reduz a foto antes de enviar). Para parar tudo: `Ctrl+C` nos terminais e `docker compose down` dentro de `aws-sam`.

## Rodar os testes

Os testes não precisam de AWS, Docker nem internet: o backend usa tabelas falsas e o front usa o test runner nativo do Node. Hoje são 255 testes no backend e 31 no front, e todos devem passar.

```powershell
# Backend (Lambdas)
cd aws-sam
python -m unittest discover -s tests
cd ..

# Front
cd pulumi/web-react
npm test
cd ../..
```

No Linux ou no WSL, `make test` roda os dois. A pipeline roda exatamente esses testes antes de cada deploy: se um falhar, nada é publicado.

## Deploy em produção

O deploy é automático: todo `git push` na `main` roda a pipeline, que testa, faz o build do front e executa `pulumi up` no stack `beatrizzcoan-org/prod`. Não rode `pulumi up` no seu computador, porque ele publicaria com os segredos locais e poderia quebrar o login do site.

1. Faça os commits e rode `git push`.
2. Acompanhe em [GitHub Actions](https://github.com/beatrizzcoan/SkateZone/actions): o job **Build e verificacao** (testes e build, uns 2 minutos) e depois **Deploy em producao** (de 5 a 10 minutos).
3. Com os dois verdes, espere alguns minutos o CloudFront atualizar, abra o site e dê `Ctrl+F5`.

A pipeline depende destes secrets do repositório (Settings → Secrets and variables → Actions):

| Secret | Uso |
| --- | --- |
| `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY` | Credenciais da AWS para o Pulumi |
| `PULUMI_ACCESS_TOKEN` | Acesso ao stack no Pulumi Cloud |
| `JWT_SECRET` | Assina os tokens do login; o authorizer usa o mesmo valor |
| `SMTP_USER` e `SMTP_PASSWORD` | Envio dos e-mails de lembrete de eventos |

### Conferir um deploy antes do push (opcional)

O `pulumi preview` mostra o que mudaria na AWS sem aplicar nada. Ele precisa de Node instalado (faz o build do front), do login no Pulumi e das credenciais da AWS no terminal. Para o preview, os segredos podem ter valores de teste.

```powershell
pulumi login
$env:AWS_ACCESS_KEY_ID = "AKIA..."
$env:AWS_SECRET_ACCESS_KEY = "sua-chave-secreta"
$env:AWS_REGION = "sa-east-1"
cd pulumi
pulumi config set --stack beatrizzcoan-org/prod --secret jwtSecret "so-para-preview"
pulumi config set --stack beatrizzcoan-org/prod smtpUser "preview@example.com"
pulumi config set --stack beatrizzcoan-org/prod --secret smtpPassword "so-para-preview"
pulumi preview --stack beatrizzcoan-org/prod
```

Depois, desfaça as mudanças locais para não commitar os segredos de teste:

```powershell
git restore Pulumi.prod.yaml web-react/dist
git clean -f web-react/dist
cd ..
```

### Dados de exemplo em produção

O banco de produção começa vazio. O script `aws-sam/seed_producao.py` grava 3 pistas e 2 eventos de exemplo, em nome da sua conta, para que você possa editá-los e excluí-los no site.

1. Entre no site uma vez com a conta Google que será dona dos itens.
2. No terminal, com as credenciais da AWS definidas (como na seção acima):

    ```powershell
    pip install boto3
    python aws-sam/seed_producao.py --dono-email seu-email@gmail.com
    ```

O script encontra as tabelas sozinho, mostra o que vai gravar e pede confirmação. Ele pode rodar de novo sem duplicar nada. Se a conta da AWS tiver os stacks `dev` e `prod`, ele pede os nomes das tabelas de produção, que aparecem nos Outputs do deploy (`--tabela-pistas`, `--tabela-eventos`, `--tabela-usuarios`). Para testar sem gravar, use `--simular`; para o DynamoDB Local, use `--local`.

## Problemas comuns

| Sintoma | Causa | Solução |
| --- | --- | --- |
| `pulumi` não é reconhecido | O terminal foi aberto antes da instalação, ou o `winget` registrou sem instalar | Instale pelo script oficial (Pré-requisitos) e rode `$env:Path += ";$HOME\.pulumi\bin"` |
| `'npm.cmd' não é reconhecido` no `pulumi preview` | Node.js não instalado; o Pulumi faz o build do front | `winget install OpenJS.NodeJS.LTS` e reabra o VS Code |
| `No valid credential sources found` | Faltam as credenciais da AWS no terminal | Defina `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` e `AWS_REGION` |
| `Missing required configuration variable 'isn20262:jwtSecret'` | Os segredos só existem na pipeline | Use os `pulumi config set` da seção de deploy (valores de teste servem) |
| `git status` mostra dezenas de arquivos modificados sem mudança real | Quebra de linha diferente (LF × CRLF) depois de copiar arquivos | `git add -A`: os arquivos idênticos somem da lista |
| O site pede login de novo ou mostra "Sua sessão expirou" | O token dura 24 horas, ou foi emitido antes de uma mudança no login | Entre de novo com o Google |
| Pista criada não aparece em outro navegador | O deploy ainda não terminou ou o CloudFront não atualizou | Confira a Action e recarregue com `Ctrl+F5` |
| Login do Google falha no `localhost` | A origem local não está autorizada no Client ID | Adicione `http://localhost:5173` no Google Cloud Console |