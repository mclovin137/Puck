package app;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class AppTest {
    @Test
    void somar() {
        assertEquals(5, App.somar(2, 3));
    }
}
