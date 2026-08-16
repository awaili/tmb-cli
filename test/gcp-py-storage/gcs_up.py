from google.cloud import storage
client = storage.Client(project="myproj")
def upload(bucket_name, key, path):
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(key)
    blob.upload_from_filename(path)
