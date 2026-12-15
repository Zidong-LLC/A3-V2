-- 044: ID corto de cada motorizado (decisión 022, reunión con A3 del 2026-12-11).
-- A3 pidió que la carga de motorizados se cruce por un ID («1, 2, 3») para poder cambiarles el
-- nombre y el teléfono desde el archivo. El `id` que ya existe es un uuid: no se puede escribir a
-- mano en un Excel. Se numera a los que ya están por orden de alta y los nuevos siguen la cuenta
-- solos. GENERATED ALWAYS: la base no deja escribirlo ni cambiarlo, porque es la llave.
-- Solo agrega una columna; ningún dato que ya existe cambia.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'couriers' AND column_name = 'numero') THEN
    ALTER TABLE couriers ADD COLUMN numero integer;

    UPDATE couriers c SET numero = orden.n
      FROM (SELECT id, row_number() OVER (ORDER BY created_at, name) AS n FROM couriers) AS orden
     WHERE orden.id = c.id;

    ALTER TABLE couriers ALTER COLUMN numero SET NOT NULL;
    ALTER TABLE couriers ADD CONSTRAINT couriers_numero_key UNIQUE (numero);
    ALTER TABLE couriers ALTER COLUMN numero ADD GENERATED ALWAYS AS IDENTITY;
    PERFORM setval(pg_get_serial_sequence('public.couriers', 'numero'), (SELECT max(numero) FROM couriers));
  END IF;
END $$;
