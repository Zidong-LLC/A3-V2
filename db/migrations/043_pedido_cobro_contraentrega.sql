-- 043: Cobro contraentrega marcado por administración (decisión 021, 2026-12-11).
-- El efectivo que cobra el motorizado no quedaba registrado en ningún lado. Quien gestiona
-- Facturación lo marca en Pedidos: cuánto, quién y cuándo. El motorizado no hace nada nuevo.
-- `cobro_alegra_id`: el pago creado en Alegra (con la factura emitida); mientras está vacío, la
-- marca se puede deshacer. Solo agrega columnas nulas: los pedidos existentes quedan igual.

ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS cobrado_at      timestamptz;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS cobrado_por     text;
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS cobrado_monto   integer
    CHECK (cobrado_monto IS NULL OR cobrado_monto > 0);
ALTER TABLE pedidos ADD COLUMN IF NOT EXISTS cobro_alegra_id text;
