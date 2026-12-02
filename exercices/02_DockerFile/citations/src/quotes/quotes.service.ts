import { Injectable, NotFoundException } from '@nestjs/common';
import { Quote } from './quote';

@Injectable()
export class QuotesService {
  // Données en mémoire : perdues au redémarrage
  private readonly quotes: Quote[] = [
    { id: 1, text: 'La simplicité est la sophistication suprême.', author: 'Léonard de Vinci' },
    { id: 2, text: "Le seul moyen de faire du bon travail est d'aimer ce que vous faites.", author: 'Steve Jobs' },
    { id: 3, text: 'Ça marche sur ma machine.', author: 'Tout développeur, un jour' },
    { id: 4, text: "Un programme n'est jamais terminé, il est seulement abandonné.", author: 'Anonyme' },
    { id: 5, text: 'Construire une fois, exécuter partout.', author: 'Docker (à peu près)' },
  ];

  findAll(): Quote[] {
    return this.quotes;
  }

  findRandom(): Quote {
    return this.quotes[Math.floor(Math.random() * this.quotes.length)];
  }

  findOne(id: number): Quote {
    const quote = this.quotes.find((q) => q.id === id);
    if (!quote) {
      throw new NotFoundException(`Citation ${id} introuvable`);
    }
    return quote;
  }

  create(text: string, author: string): Quote {
    const quote = { id: this.quotes.length + 1, text, author: author || 'Anonyme' };
    this.quotes.push(quote);
    return quote;
  }
}
