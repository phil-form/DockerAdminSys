import { Global, Module } from '@nestjs/common';
import { Pool } from 'pg';

// Jeton d'injection du pool de connexions PostgreSQL
export const PG_POOL = 'PG_POOL';

@Global()
@Module({
  providers: [
    {
      provide: PG_POOL,
      // Paramètres de connexion lus dans les variables d'environnement
      useFactory: () => {
        const pool = new Pool({
          host: process.env.DB_HOST ?? 'localhost',
          port: Number(process.env.DB_PORT ?? 5432),
          user: process.env.DB_USER ?? 'citations',
          password: process.env.DB_PASSWORD ?? 'citations',
          database: process.env.DB_NAME ?? 'citations',
          connectionTimeoutMillis: 3000, // Abandon si la base ne répond pas en 3 s
          query_timeout: 5000,
        });
        // Perte de connexion (base arrêtée…) : on journalise au lieu de planter ;
        // /health renvoie 503 tant que la base ne répond plus
        pool.on('error', (err) => console.error(`PostgreSQL : ${err.message}`));
        return pool;
      },
    },
  ],
  exports: [PG_POOL],
})
export class DatabaseModule {}
