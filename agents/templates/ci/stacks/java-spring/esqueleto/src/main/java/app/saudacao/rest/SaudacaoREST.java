package app.saudacao.rest;

import app.saudacao.actor.SaudarActor;
import app.saudacao.dto.SaudacaoRespostaDTO;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/saudacao")
public class SaudacaoREST {
    private final SaudarActor saudar;

    SaudacaoREST(SaudarActor saudar) {
        this.saudar = saudar;
    }

    @GetMapping
    public SaudacaoRespostaDTO consultar() {
        return saudar.executar();
    }
}
