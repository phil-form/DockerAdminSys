import { BadRequestException, Body, Controller, Get, Param, ParseIntPipe, Post } from '@nestjs/common';
import { Quote } from './quote';
import { QuotesService } from './quotes.service';

@Controller('quotes')
export class QuotesController {
  constructor(private readonly quotesService: QuotesService) {}

  @Get()
  findAll(): Promise<Quote[]> {
    return this.quotesService.findAll();
  }

  // Déclarée avant ':id' pour ne pas être capturée par celle-ci
  @Get('random')
  findRandom(): Promise<Quote> {
    return this.quotesService.findRandom();
  }

  @Get(':id')
  findOne(@Param('id', ParseIntPipe) id: number): Promise<Quote> {
    return this.quotesService.findOne(id);
  }

  @Post()
  create(@Body() body: { text?: string; author?: string }): Promise<Quote> {
    if (!body?.text) {
      throw new BadRequestException('Le champ "text" est obligatoire');
    }
    return this.quotesService.create(body.text, body.author ?? '');
  }
}
