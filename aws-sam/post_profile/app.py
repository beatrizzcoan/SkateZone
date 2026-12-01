import json
import os
import boto3

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('TABLE_NAME', 'skatezone-users')
table = dynamodb.Table(table_name)

def lambda_handler(event, context):
    try:
        body = json.loads(event.get('body') or '{}')
        user_id = body.get('id')

        if not user_id:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"message": "O campo 'id' é obrigatório para atualizar o perfil."})
            }

        name = body.get('name')
        city = body.get('city')
        stance = body.get('stance', 'goofy')

        table.update_item(
            Key={'id': user_id},
            UpdateExpression="SET #n = :name, city = :city, stance = :stance",
            ExpressionAttributeNames={'#n': 'name'},
            ExpressionAttributeValues={
                ':name': name,
                ':city': city,
                ':stance': stance
            }
        )

        response = table.get_item(Key={'id': user_id})
        updated_user = response.get('Item', {})

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Perfil atualizado com sucesso.", "user": updated_user})
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"message": "Erro ao atualizar perfil.", "error": str(e)})
        }