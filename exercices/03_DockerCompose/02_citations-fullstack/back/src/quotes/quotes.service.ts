import { Inject, Injectable, NotFoundException } from '@nestjs/common';
import { Pool } from 'pg';
import { PG_POOL } from '../database/database.module';
import { Quote } from './quote';

@Injectable()
export class QuotesService {
  // Les citations sont stockées dans PostgreSQL (table "quotes")
  constructor(@Inject(PG_POOL) private readonly pool: Pool) {}

  async findAll(): Promise<Quote[]> {
    const { rows } = await this.pool.query<Quote>('SELECT id, text, author FROM quotes ORDER BY id');
    return rows;
  }

  async findRandom(): Promise<Quote> {
    const { rows } = await this.pool.query<Quote>(
      'SELECT id, text, author FROM quotes ORDER BY random() LIMIT 1',
    );
    if (rows.length === 0) {
      throw new NotFoundException('Aucune citation en base');
    }
    return rows[0];
  }

  async findOne(id: number): Promise<Quote> {
    const { rows } = await this.pool.query<Quote>('SELECT id, text, author FROM quotes WHERE id = $1', [id]);
    if (rows.length === 0) {
      throw new NotFoundException(`Citation ${id} introuvable`);
    }
    return rows[0];
  }

  async create(text: string, author: string): Promise<Quote> {
    const { rows } = await this.pool.query<Quote>(
      'INSERT INTO quotes (text, author) VALUES ($1, $2) RETURNING id, text, author',
      [text, author || 'Anonyme'],
    );
    return rows[0];
  }
}
