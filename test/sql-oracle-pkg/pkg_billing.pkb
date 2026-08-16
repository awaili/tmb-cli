CREATE OR REPLACE PACKAGE BODY pkg_billing AS
  PROCEDURE settle(p_id IN NUMBER) AS
    v_amt NUMBER;
    v_now DATE := SYSDATE;
  BEGIN
    SELECT NVL(amount, 0) INTO v_amt FROM orders WHERE id = p_id;
    DBMS_OUTPUT.PUT_LINE('settle ' || v_amt || ' at ' || v_now);
    UPDATE orders SET settled = 'Y' WHERE id = p_id;
  END;
END pkg_billing;
