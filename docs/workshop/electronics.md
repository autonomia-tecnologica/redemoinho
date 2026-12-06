# eletrônica de bancada

Kit para montar e prototipar em 3,3 V e 5 V: Pico, Badger, sensor I2C/SPI, header e fio volante.
Não cobre RF, potência, SMD fino nem placa própria.

Nível: hobbista sério, o item mais barato que não frustra, não o mais barato e não o de bancada
profissional. Faixa de preço é ordem de grandeza; compra e cotação ficam na `~/Documents/Biblioteca`.

## Protoboard

| spec | mínimo | por quê |
|---|---|---|
| pontos | 830 (full-size) | cabe dois módulos e ainda sobra linha de alimentação |
| barras | duas de alimentação, uma de cada lado | 3,3 V e 5 V sem jumper atravessando |
| passo | 2,54 mm | header e jumper dupont encaixam |

Quantidade: **2**, uma montada, uma livre para o projeto seguinte.

**Evite:** 400 pontos (não cabe módulo + sensor), 170 pontos (brinquedo), base adesiva que solta.

## Jumpers

| spec | mínimo | por quê |
|---|---|---|
| passo | 2,54 mm, dupont | padrão de header e breadboard |
| comprimento | 20 cm | alcança entre duas breadboards |
| tipos | macho-macho, macho-fêmea, fêmea-fêmea | cada montagem pede um |
| fio | 26 AWG, terminal crimpado | terminal solto é a causa de mau contato |

Quantidade: **40 de cada tipo** (120 no total), mais um punhado de 10 cm para placa densa.

**Evite:** só 10 cm (não alcança), jumper com terminal que gira, fita flat soldada no pino.

## Headers

| spec | mínimo | por quê |
|---|---|---|
| passo | 2,54 mm | breadboard, dupont e placa perfurada |
| formato | tira de 40 pinos, macho e fêmea | corta no tamanho do projeto |
| extra | 90° (right-angle) | quando o módulo fica paralelo à placa |

Quantidade: **5 tiras macho + 5 fêmea** (40 pinos cada).

**Evite:** pino redondo para dupont, tira com pino torto, header sem plástico entre pinos.

## Fio

| spec | uso |
|---|---|
| silicone 24–26 AWG, 5 cores | ligação volante, aguenta dobra e calor |
| sólido 22 AWG | jumper de breadboard que não amassa |
| 30 AWG | rework e fio fino (só quando precisar) |

Quantidade: **5 m por cor** do 24 AWG; 1 m do 22 sólido.

**Evite:** fio de telefone rígido, fio esmaltado sem decapar, cabo de rede como fio flexível.

## Passivos

| item | quantidade | por quê |
|---|---|---|
| resistor 1/4 W | kit E12 (600 pcs) ou 10 de cada: 220 Ω, 1 k, 4,7 k, 10 k | pull-up, LED, divisor; some sozinho |
| cerâmico 100 nF | 50 | desacoplamento em todo CI |
| cerâmico 10 µF | 20 | reservatório perto do regulador |
| cerâmico 22 pF | 20 | cristal, quando aparecer |
| eletrolítico 10/47/100/470 µF, 16–25 V | 10 de cada | entrada de fonte e filtro |
| LED 5 mm vermelho/verde/azul | 20 de cada | indicador de estado |
| diodo 1N4148 | 20 | proteção e chaveamento rápido |
| diodo 1N4007 | 10 | proteção de alimentação |
| transistor 2N2222/BC547 | 10 | chave de baixo sinal |
| MOSFET lógico AO3400 | 5 | chave de carga em 3,3 V |

**Evite:** "kit 2.000 peças" aleatório (valor inútil, tolerância ruim), eletrolítico sem marca,
resistor de 1/8 W de perna curta (não firma na breadboard).

## Alimentação

| item | quando |
|---|---|
| carregador USB 5 V 2 A + cabo | bancada toda |
| AMS1117-3,3 (5 un.) | 5 V → 3,3 V em protoboard |
| buck LM2596 (1 un.) | carga acima de ~500 mA |
| fonte de bancada com limite de corrente | teto; só quando o projeto pedir |

**Evite:** módulo MB102 como fonte de precisão, fonte sem limite de corrente, pilha 9 V para motor.

## Medição

| item | spec | por quê |
|---|---|---|
| multímetro | continuidade, diodo, V DC, resistência (ver `soldering.md`) | o básico de todo debug |
| medidor USB | tensão, corrente, mAh | ver consumo e queda antes de culpar o código |
| analisador lógico 8 canais | clone Saleae + PulseView | I2C/SPI sem adivinhar |
| osciloscópio 2 canais | teto, não agora | só quando o sinal analógico for o problema |

**Evite:** "osciloscópio" de R$150 (200 kHz não mede nada útil), medidor USB sem corrente.

## Estoque mínimo

Consumível que se repete em todo projeto; repõe quando acabar.

| item | quantidade |
|---|---|
| jumper 20 cm (M-M, M-F, F-F) | 40 de cada |
| header 2,54 mm macho / fêmea | 5 tiras de cada |
| fio silicone 24 AWG, 5 cores | 5 m por cor |
| resistor 1/4 W | kit E12 ou 10 de cada valor comum |
| cerâmico 100 nF | 50 |
| LED 5 mm | 20 por cor |
| termorretrátil | sortimento |
| placa perfurada 5×7 cm | 5 |
| cabo Qwiic/STEMMA QT | 2 |

Ferramenta (compra uma vez) e componente de projeto (sensor, módulo, CI) não entram em estoque: o
primeiro é da bancada, o segundo só existe quando o projeto pede.

## Piso e teto

| item | piso | recomendado | teto |
|---|---|---|---|
| protoboard | 400 pontos | 830 pontos, duas | placa de distribuição dedicada |
| jumper | 1 conjunto M-M 20 cm | 3 conjuntos, 40 de cada | kit com 10/20/30 cm |
| header | 1 tira macho | 5 macho + 5 fêmea | right-angle + crimp JST |
| fonte | USB do PC | carregador 5 V 2 A + AMS1117 | fonte de bancada com limite |
| medição | multímetro | multímetro + medidor USB | + analisador lógico 8 canais |
| osciloscópio | nenhum | nenhum | DSO 2 canais (não agora) |

## Ordem de compra (se começar do zero)

1. Duas breadboards 830 pontos e três conjuntos de jumper.
2. Cinco tiras de header macho e cinco fêmea.
3. Kit de resistor, 100 nF e LED.
4. Fio silicone 24 AWG em cinco cores.
5. Carregador 5 V 2 A, AMS1117 e medidor USB.
6. Caixa organizadora com divisórias e etiqueta.

Componente sem rótulo não entra na gaveta: o custo de procurar é maior que o de comprar de novo.
