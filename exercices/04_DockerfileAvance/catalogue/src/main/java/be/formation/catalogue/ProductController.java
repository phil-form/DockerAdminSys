package be.formation.catalogue;

import java.lang.management.ManagementFactory;
import java.net.InetAddress;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api")
public class ProductController {
    private final ProductService service;
    private final String message;

    public ProductController(ProductService service, @Value("${catalogue.message}") String message) {
        this.service = service;
        this.message = message;
    }

    @GetMapping("/products")
    public List<Product> list(@RequestParam(required = false) String category) {
        return service.findAll(category);
    }

    @GetMapping("/products/{id}")
    public Product get(@PathVariable int id) {
        return service.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Produit " + id + " introuvable"));
    }

    @PostMapping("/products")
    @ResponseStatus(HttpStatus.CREATED)
    public Product create(@RequestBody Product body) {
        try {
            return service.create(body.name(), body.category(), body.price());
        } catch (IllegalArgumentException e) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, e.getMessage());
        }
    }

    @GetMapping("/info")
    public Map<String, Object> info() throws Exception {
        Runtime rt = Runtime.getRuntime();
        return Map.of(
                "message", message,
                "hostname", InetAddress.getLocalHost().getHostName(),
                "java", System.getProperty("java.version"),
                "processors", rt.availableProcessors(),
                "maxHeapMb", rt.maxMemory() / 1024 / 1024,
                "uptimeMs", ManagementFactory.getRuntimeMXBean().getUptime());
    }
}
