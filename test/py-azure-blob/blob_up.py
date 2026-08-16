from azure.storage.blob import BlobServiceClient
client = BlobServiceClient(account_url="https://x.blob.core.windows.net", credential="key")
def upload(container, blob, path):
    with open(path, "rb") as data:
        client.get_blob_client(container, blob).upload_blob(data)
