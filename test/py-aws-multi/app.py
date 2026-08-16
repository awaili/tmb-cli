import boto3
s3 = boto3.client("s3", region_name="us-east-1")
sqs = boto3.client("sqs", region_name="us-east-1")
dyn = boto3.client("dynamodb", region_name="us-east-1")
def upload(bucket, key, body):
    s3.put_object(Bucket=bucket, Key=key, Body=body)
def send(queue_url, msg):
    sqs.send_message(QueueUrl=queue_url, MessageBody=msg)
def put_user(user_id, attrs):
    dyn.put_item(TableName="users", Item=attrs)
