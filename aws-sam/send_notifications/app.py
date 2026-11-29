import json

def lambda_handler(event, context):
    body = json.loads(event.get('body') or '{}')
    
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
        "body": json.dumps({
            "message": "Notificação enviada com sucesso.",
            "target": body.get('target', 'all')
        })
    }