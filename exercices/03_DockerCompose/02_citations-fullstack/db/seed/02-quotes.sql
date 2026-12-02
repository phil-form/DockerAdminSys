-- Données initiales (seed) : quelques citations
-- Les fichiers de /docker-entrypoint-initdb.d/ sont exécutés par ordre alphabétique :
-- 01-schema.sql (table) avant 02-quotes.sql (données)
INSERT INTO quotes (text, author) VALUES
    ('La simplicité est la sophistication suprême.', 'Léonard de Vinci'),
    ('Le seul moyen de faire du bon travail est d''aimer ce que vous faites.', 'Steve Jobs'),
    ('Ça marche sur ma machine.', 'Tout développeur, un jour'),
    ('Un programme n''est jamais terminé, il est seulement abandonné.', 'Anonyme'),
    ('Construire une fois, exécuter partout.', 'Docker (à peu près)'),
    ('Les programmes doivent être écrits pour être lus par des humains, et accessoirement exécutés par des machines.', 'Harold Abelson'),
    ('Premature optimization is the root of all evil.', 'Donald Knuth'),
    ('Il y a deux choses difficiles en informatique : l''invalidation de cache et nommer les choses.', 'Phil Karlton'),
    ('Talk is cheap. Show me the code.', 'Linus Torvalds'),
    ('L''expérience est le nom que chacun donne à ses erreurs.', 'Oscar Wilde');
