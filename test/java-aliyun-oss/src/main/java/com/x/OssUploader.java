package com.x;
import com.aliyun.oss.OSS;
import com.aliyun.oss.OSSClientBuilder;
public class OssUploader {
    static OSS oss = new OSSClientBuilder().build("oss-cn-hangzhou.aliyuncs.com", "id", "key");
    public static void upload(String bucket, String key, java.io.File f) {
        oss.putObject(bucket, key, f);
    }
}
