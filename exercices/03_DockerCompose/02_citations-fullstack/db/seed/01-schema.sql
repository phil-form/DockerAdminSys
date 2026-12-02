-- Schéma de la base "citations"
-- Exécuté UNE SEULE FOIS par l'image postgres, au premier démarrage
-- (dossier de données vide), depuis /docker-entrypoint-initdb.d/
CREATE TABLE IF NOT EXISTS quotes (
    id         SERIAL       PRIMARY KEY,
    text       TEXT         NOT NULL,
    author     VARCHAR(255) NOT NULL DEFAULT 'Anonyme',
    created_at TIMESTAMPTZ  NOT NULL DEFAULT now()
);
