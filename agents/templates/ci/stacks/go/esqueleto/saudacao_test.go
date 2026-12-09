package saudacao

import "testing"

func TestSaudar(t *testing.T) {
	if got := Saudar("Puck"); got != "Olá, Puck!" {
		t.Fatalf("saudação inesperada: %q", got)
	}
}
