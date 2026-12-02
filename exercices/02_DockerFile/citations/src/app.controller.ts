import { Controller, Get, Header } from '@nestjs/common';
import { hostname } from 'os';

// Version de l'application, affichée par /info
export const VERSION = '1.0.0';

@Controller()
export class AppController {
  // Page d'accueil : affiche une citation au hasard
  @Get()
  @Header('Content-Type', 'text/html; charset=utf-8')
  home(): string {
    return `<!doctype html>
<html lang="fr">
<head><meta charset="utf-8"><title>Citations</title>
<style>
  body { font-family: Georgia, serif; background: #1e1e2e; color: #eee; display: grid; place-items: center; min-height: 100vh; margin: 0; }
  main { max-width: 640px; padding: 1rem; text-align: center; }
  blockquote { font-size: 1.6rem; margin: 0 0 1rem; } cite { color: #e0234e; }
  button { margin-top: 2rem; padding: .6rem 1.2rem; border: 0; border-radius: 6px; background: #e0234e; color: #fff; font: bold 1rem system-ui; cursor: pointer; }
  footer { margin-top: 2rem; color: #888; font: .85rem system-ui; }
</style></head>
<body><main>
  <blockquote id="text">…</blockquote><cite id="author"></cite>
  <div><button onclick="load()">Une autre !</button></div>
  <footer>v${VERSION} · conteneur ${hostname()}</footer>
</main>
<script>
  async function load() {
    const q = await (await fetch('/quotes/random')).json();
    document.getElementById('text').textContent = '« ' + q.text + ' »';
    document.getElementById('author').textContent = '— ' + q.author;
  }
  load();
</script></body></html>`;
  }

  // Informations sur l'instance
  @Get('info')
  info() {
    return { version: VERSION, hostname: hostname(), node: process.version };
  }

  // Contrôle de santé
  @Get('health')
  health() {
    return { status: 'ok' };
  }
}
