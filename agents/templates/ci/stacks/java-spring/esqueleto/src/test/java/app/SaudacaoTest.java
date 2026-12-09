package app;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class SaudacaoTest {
    @Autowired
    private MockMvc cliente;

    @Test
    void respondeComSaudacao() throws Exception {
        cliente.perform(get("/saudacao"))
                .andExpect(status().isOk())
                .andExpect(content().string("Olá, mundo!"));
    }
}
