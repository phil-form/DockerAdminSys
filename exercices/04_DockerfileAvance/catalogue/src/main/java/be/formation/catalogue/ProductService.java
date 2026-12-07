package be.formation.catalogue;

import java.math.BigDecimal;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import org.springframework.stereotype.Service;

@Service
public class ProductService {
    // Données en mémoire
    private final List<Product> products = new CopyOnWriteArrayList<>(List.of(
            new Product(1, "Docker en pratique", "livre", new BigDecimal("39.90")),
            new Product(2, "Tasse « It works on my machine »", "goodies", new BigDecimal("12.50")),
            new Product(3, "Formation Docker avancé", "formation", new BigDecimal("1490.00")),
            new Product(4, "Autocollant baleine", "goodies", new BigDecimal("2.00"))));
    private final AtomicInteger nextId = new AtomicInteger(5);

    public List<Product> findAll(String category) {
        if (category == null || category.isBlank()) {
            return products;
        }
        return products.stream().filter(p -> p.category().equalsIgnoreCase(category)).toList();
    }

    public Optional<Product> findById(int id) {
        return products.stream().filter(p -> p.id() == id).findFirst();
    }

    public Product create(String name, String category, BigDecimal price) {
        if (name == null || name.isBlank()) {
            throw new IllegalArgumentException("Le nom est obligatoire");
        }
        if (price == null || price.signum() < 0) {
            throw new IllegalArgumentException("Le prix doit être positif");
        }
        Product p = new Product(nextId.getAndIncrement(), name, category == null ? "divers" : category, price);
        products.add(p);
        return p;
    }
}
