import boto3
s3 = boto3.client("s3", region_name="us-east-1")
def upload(bucket, key, body):
    s3.put_object(Bucket=bucket, Key=key, Body=body)
def download(bucket, key):
    return s3.get_object(Bucket=bucket, Key=key)["Body"].read()
