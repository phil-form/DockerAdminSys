import { NestFactory } from '@nestjs/core';
import { Pool } from 'pg';
import { AppModule } from './app.module';
import { PG_POOL } from './database/database.module';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);

  // Vérification de la connexion à PostgreSQL AVANT d'accepter des requêtes :
  // si la base est injoignable, l'application s'arrête avec une erreur explicite
  const pool = app.get<Pool>(PG_POOL);
  try {
    await pool.query('SELECT 1');
    console.log(`connexion à PostgreSQL ok (${process.env.DB_HOST ?? 'localhost'})`);
  } catch (err) {
    console.error(`impossible de joindre PostgreSQL (${process.env.DB_HOST ?? 'localhost'}) : ${(err as Error).message}`);
    process.exit(1);
  }

  // Port d'écoute, modifiable par variable d'environnement
  const port = Number(process.env.PORT ?? 3000);
  await app.listen(port);
  console.log(`citations-back à l'écoute sur le port ${port}`);
}
bootstrap();
