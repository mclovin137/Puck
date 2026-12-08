<?php

declare(strict_types=1);

require __DIR__ . '/../src/saudacao.php';

if (saudar('Puck') !== 'Olá, Puck!') {
    throw new RuntimeException('Saudação inesperada');
}
