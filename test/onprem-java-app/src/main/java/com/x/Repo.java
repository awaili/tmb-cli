package com.x;
import java.sql.Connection;
import java.sql.DriverManager;
public class Repo {
    public static Connection conn() throws Exception {
        Class.forName("oracle.jdbc.OracleDriver");
        return DriverManager.getConnection("jdbc:oracle:thin:@localhost:1521:ORCL", "u", "p");
    }
}
