import { Controller, Get, Inject, ServiceUnavailableException } from '@nestjs/common';
import { hostname } from 'os';
import { Pool } from 'pg';
import { PG_POOL } from './database/database.module';

// Version de l'application, affichée par /info
export const VERSION = '2.0.0';

@Controller()
export class AppController {
  constructor(@Inject(PG_POOL) private readonly pool: Pool) {}

  // Informations sur l'instance
  @Get('info')
  async info() {
    const { rows } = await this.pool.query('SELECT count(*)::int AS quotes FROM quotes');
    return {
      version: VERSION,
      hostname: hostname(),
      node: process.version,
      database: process.env.DB_HOST ?? 'localhost',
      quotes: rows[0].quotes,
    };
  }

  // Contrôle de santé : l'API ET la base doivent répondre
  @Get('health')
  async health() {
    try {
      await this.pool.query('SELECT 1');
      return { status: 'ok', database: 'up' };
    } catch {
      throw new ServiceUnavailableException({ status: 'error', database: 'down' });
    }
  }
}
