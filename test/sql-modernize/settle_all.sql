CREATE OR REPLACE PROCEDURE settle_all() AS $$
DECLARE r RECORD;
BEGIN
  FOR r IN SELECT id FROM orders WHERE settled = 'N' LOOP
    UPDATE orders SET settled = 'Y', settled_at = now() WHERE id = r.id;
  END LOOP;
END;
$$ LANGUAGE plpgsql;
