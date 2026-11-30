import json
import os
import urllib.request
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-users')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        credential = body.get('credential')  # Google ID Token enviado pelo React

        if not credential:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"message": "O campo 'credential' (Google ID Token) é obrigatório."})
            }

        # Valida o ID Token diretamente com a API de validação do Google (sem necessidade de libs extras)
        google_url = f"https://oauth2.googleapis.com/tokeninfo?id_token={credential}"
        req = urllib.request.Request(google_url)
        with urllib.request.urlopen(req) as response:
            user_info = json.loads(response.read().decode('utf-8'))

        if "error" in user_info:
            return {
                "statusCode": 401,
                "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"message": "Token do Google inválido ou expirado."})
            }

        user_id = user_info['sub']  # ID único permanente do usuário no Google
        email = user_info.get('email')
        name = user_info.get('name', '')
        picture = user_info.get('picture', '')

        # Verifica se o usuário já existe no DynamoDB (UC01 / RF04)
        db_response = table.get_item(Key={'id': user_id})
        existing_user = db_response.get('Item')

        if not existing_user:
            # Fluxo Alternativo UC01: Primeiro acesso -> Cria perfil básico
            user_item = {
                'id': user_id,
                'email': email,
                'name': name,
                'picture': picture,
                'city': '',
                'role': 'user',  # 'user' ou 'admin'
                'created_at': user_info.get('iat')
            }
            table.put_item(Item=user_item)
            user_data = user_item
        else:
            user_data = existing_user

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({
                "message": "Autenticação realizada com sucesso.",
                "user": user_data,
                "token": credential
            })
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao processar autenticação.", "error": str(e)})
        }