package app;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

@Path("/saudacao")
public class Saudacao {
    @GET
    @Produces(MediaType.TEXT_PLAIN)
    public String responder() {
        return "Olá, mundo!";
    }
}
