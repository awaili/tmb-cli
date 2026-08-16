import oss2
auth = oss2.Auth("LTAIxxxx", "secret")
bucket = oss2.Bucket(auth, "oss-cn-hangzhou.aliyuncs.com", "mybucket")
def upload(key, body):
    bucket.put_object(key, body)
def download(key):
    return bucket.get_object(key).read()
