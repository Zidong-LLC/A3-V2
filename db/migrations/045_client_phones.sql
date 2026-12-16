-- 045: A qué veterinaria pertenece cada número de WhatsApp (reunión con A3 del 2026-12-11).
-- Se guarda cuando ese número registra una orden: la próxima vez el bot ya sabe quién escribe y
-- no vuelve a pedir el NIT. Es la última veterinaria que usó el número. Para ver resultados se
-- siguen exigiendo el nombre y el NIT: el número no reemplaza esa verificación.
-- Solo agrega una tabla; ningún dato que ya existe cambia.

CREATE TABLE IF NOT EXISTS client_phones (
    phone       text PRIMARY KEY CHECK (phone ~ '^[0-9]{10}$'),
    client_id   uuid NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE client_phones ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON client_phones FROM anon, authenticated;
