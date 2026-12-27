package app.saudacao.actor;

import app.saudacao.dto.SaudacaoRespostaDTO;
import jakarta.enterprise.context.ApplicationScoped;

/** Um caso de uso por actor. */
@ApplicationScoped
public class SaudarActor {
    public SaudacaoRespostaDTO executar() {
        return new SaudacaoRespostaDTO("Olá, mundo!");
    }
}
