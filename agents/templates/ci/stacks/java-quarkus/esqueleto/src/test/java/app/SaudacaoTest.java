package app;

import io.quarkus.test.junit.QuarkusTest;
import org.junit.jupiter.api.Test;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.is;

@QuarkusTest
class SaudacaoTest {
    @Test
    void respondeComSaudacao() {
        given()
                .when().get("/api/v1/saudacao")
                .then()
                .statusCode(200)
                .body("mensagem", is("Olá, mundo!"));
    }
}
