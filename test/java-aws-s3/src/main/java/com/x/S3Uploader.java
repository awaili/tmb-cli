package com.x;
import com.amazonaws.services.s3.AmazonS3;
import com.amazonaws.services.s3.AmazonS3ClientBuilder;
import com.amazonaws.services.s3.model.PutObjectRequest;
import java.sql.Connection;
import java.sql.DriverManager;
public class S3Uploader {
    static AmazonS3 s3 = AmazonS3ClientBuilder.standard().withRegion("us-east-1").build();
    public static Connection db() throws Exception {
        Class.forName("oracle.jdbc.OracleDriver");
        return DriverManager.getConnection("jdbc:oracle:thin:@dbhost:1521:ORCL", "u", "p");
    }
    public static void upload(String bucket, String key, java.io.File f) {
        s3.putObject(new PutObjectRequest(bucket, key, f));
    }
}
