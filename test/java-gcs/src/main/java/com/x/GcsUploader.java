package com.x;
import com.google.cloud.storage.Storage;
import com.google.cloud.storage.StorageOptions;
import com.google.cloud.storage.BlobId;
import com.google.cloud.storage.BlobInfo;
public class GcsUploader {
    static Storage storage = StorageOptions.getDefaultInstance().getService();
    public static void upload(String bucket, String key, java.io.File f) {
        storage.create(BlobInfo.newBuilder(BlobId.of(bucket, key)).build(), f);
    }
}
