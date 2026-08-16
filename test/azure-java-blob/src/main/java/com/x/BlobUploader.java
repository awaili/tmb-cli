package com.x;
import com.azure.storage.blob.BlobServiceClient;
import com.azure.storage.blob.BlobServiceClientBuilder;
public class BlobUploader {
    static BlobServiceClient client = new BlobServiceClientBuilder().connectionString("DefaultEndpointsProtocol=https;AccountName=x").buildClient();
    public static void upload(String container, String blob, java.io.File f) {
        client.getBlobContainerClient(container).getBlobClient(blob).uploadFromFile(f.getAbsolutePath());
    }
}
