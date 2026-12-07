package be.formation.catalogue;

import java.math.BigDecimal;

public record Product(int id, String name, String category, BigDecimal price) {}
