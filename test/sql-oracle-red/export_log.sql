CREATE OR REPLACE PROCEDURE export_log(p_path IN VARCHAR2, p_msg IN VARCHAR2) AS
  f UTL_FILE.FILE_TYPE;
  v_now DATE := SYSDATE;
BEGIN
  f := UTL_FILE.FOPEN(p_path, 'log.txt', 'W');
  UTL_FILE.PUT_LINE(f, p_msg || ' at ' || v_now);
  UTL_FILE.FCLOSE(f);
END;
