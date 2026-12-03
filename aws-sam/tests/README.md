# Testes das Lambdas

Testes unitários das Lambdas em Python, usando só a biblioteca padrão (`unittest`).
Não precisam de AWS, Docker nem DynamoDB local: o `boto3.resource` é substituído por
tabelas falsas (`MagicMock`) em `helpers.py`.

```bash
cd aws-sam
python3 -m unittest discover -s tests -v   # ou: pytest tests
```

Na raiz do projeto: `make test` (Lambdas + front-end).

## Convenções

- `FakeTracksTable` (em `test_tracks.py`) simula a tabela de pistas em memória para testar a
  avaliação única por usuário e a concorrência (escritas condicionais com nova tentativa).
- `test_template.py` garante que todo `CodeUri` do `template.yaml` existe e que nenhuma Lambda
  fica esquecida fora do template.
- Para registrar um bug conhecido sem quebrar o CI, use `@unittest.expectedFailure` e descreva o
  comportamento correto no teste; quando o bug for corrigido o `unittest` avisa com
  **unexpected success** e basta remover o decorador.
