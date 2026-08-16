DELIMITER $$
CREATE PROCEDURE settle(IN p_id INT)
BEGIN
  DECLARE v_amt INT;
  SELECT IFNULL(amount, 0) INTO v_amt FROM orders WHERE id = p_id;
  UPDATE orders SET settled = 'Y' WHERE id = p_id;
END$$
DELIMITER ;
