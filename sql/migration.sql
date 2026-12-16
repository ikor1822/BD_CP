CREATE TABLE IF NOT EXISTS workshop_settings (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    max_cars INTEGER NOT NULL DEFAULT 10 CHECK (max_cars > 0),
    default_stay_days INTEGER NOT NULL DEFAULT 3 CHECK (default_stay_days > 0)
);

INSERT INTO workshop_settings (id, max_cars, default_stay_days)
VALUES (1, 10, 3)
ON CONFLICT (id) DO NOTHING;
