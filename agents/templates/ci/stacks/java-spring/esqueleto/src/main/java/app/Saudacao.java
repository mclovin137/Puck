package app;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class Saudacao {
    @GetMapping("/saudacao")
    public String responder() {
        return "Olá, mundo!";
    }
}
