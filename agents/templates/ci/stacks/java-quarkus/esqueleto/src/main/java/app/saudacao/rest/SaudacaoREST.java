package app.saudacao.rest;

import app.saudacao.actor.SaudarActor;
import app.saudacao.dto.SaudacaoRespostaDTO;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

@Path("/api/v1/saudacao")
@Produces(MediaType.APPLICATION_JSON)
public class SaudacaoREST {
    private final SaudarActor saudar;

    SaudacaoREST(SaudarActor saudar) {
        this.saudar = saudar;
    }

    @GET
    public SaudacaoRespostaDTO consultar() {
        return saudar.executar();
    }
}
