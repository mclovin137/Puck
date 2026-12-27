package app.saudacao.actor;

import app.saudacao.dto.SaudacaoRespostaDTO;
import org.springframework.stereotype.Component;

/** Um caso de uso por actor. */
@Component
public class SaudarActor {
    public SaudacaoRespostaDTO executar() {
        return new SaudacaoRespostaDTO("Olá, mundo!");
    }
}
