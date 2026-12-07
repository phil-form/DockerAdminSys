package be.formation.catalogue;

import static org.junit.jupiter.api.Assertions.*;

import java.math.BigDecimal;
import org.junit.jupiter.api.Test;

class ProductServiceTest {
    private final ProductService service = new ProductService();

    @Test
    void filtreParCategorie() {
        assertEquals(2, service.findAll("goodies").size());
        assertEquals(4, service.findAll(null).size());
    }

    @Test
    void creationAttribueUnNouvelIdentifiant() {
        Product p = service.create("Sweat Docker", "goodies", new BigDecimal("45.00"));
        assertEquals(5, p.id());
        assertTrue(service.findById(5).isPresent());
    }

    @Test
    void prixNegatifRefuse() {
        assertThrows(IllegalArgumentException.class,
                () -> service.create("Erreur", "divers", new BigDecimal("-1")));
    }
}
