import { Module } from '@nestjs/common';
import { AppController } from './app.controller';
import { DatabaseModule } from './database/database.module';
import { QuotesModule } from './quotes/quotes.module';

@Module({
  imports: [DatabaseModule, QuotesModule],
  controllers: [AppController],
})
export class AppModule {}
