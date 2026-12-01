import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('skatezone-tracks')

# Busca todas as pistas no DynamoDB
response = table.scan()
items = response.get('Items', [])

print(f"Encontrados {len(items)} itens na tabela.")

# Apaga os itens de teste/corrompidos (que não têm nome válido ou coordenadas numéricas)
for item in items:
    track_id = item.get('id') or item.get('track_id')
    name = item.get('name') or item.get('nome') or ""
    
    # Se for uma pista de teste sem coordenadas válidas ou com nome corrompido
    if name in ["SKATE", "ffhj"] or len(name) < 3 or 'lat' not in item:
        print(f"Deletando item corrompido: ID={track_id}, Name={name}")
        table.delete_item(Key={'id': track_id})

print("Limpeza do DynamoDB concluída!")