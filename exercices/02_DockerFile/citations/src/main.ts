import { NestFactory } from '@nestjs/core';
import { AppModule } from './app.module';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  // Port d'écoute, modifiable par variable d'environnement
  const port = Number(process.env.PORT ?? 3000);
  await app.listen(port);
  console.log(`citations à l'écoute sur le port ${port}`);
}
bootstrap();
