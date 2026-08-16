#include <aws/s3/S3Client.h>
#include <aws/s3/model/PutObjectRequest.h>
#include <aws/core/Aws.h>
void upload(const std::string& bucket, const std::string& key, const std::string& path) {
    Aws::S3::S3Client s3;
    Aws::S3::Model::PutObjectRequest req;
    req.SetBucket(bucket.c_str());
    req.SetKey(key.c_str());
    auto input = Aws::MakeShared<Aws::FStream>("alloc", path.c_str(), std::ios_base::in | std::ios_base::binary);
    req.SetBody(input);
    s3.PutObject(req);
}
int main(){ return 0; }
