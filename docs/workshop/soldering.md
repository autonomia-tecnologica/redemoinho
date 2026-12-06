# solda

Kit para soldar eletrônica de bancada: through-hole e SMD de componente grande (headers, fios,
Pico, Badger). Não cobre BGA nem retrabalho com ar quente.

Nível: hobbista sério, o item mais barato que não frustra, não o mais barato e não o de bancada
profissional. Faixa de preço é ordem de grandeza; compra e cotação ficam na `~/Documents/Biblioteca`.

## Estação

| spec | mínimo | por quê |
|---|---|---|
| controle de temperatura | ajuste contínuo, não botão liga/desliga | sem controle a ponta oxida e a junta sai fria |
| potência | 60 W+ em ponta T12, 50 W+ em cerâmica | recuperação térmica em plano de GND e conector |
| ponta intercambiável | sim, padrão do fabricante | ponta é consumível e define o trabalho |
| aterrada | sim | evita fuga e descarga em componente |

Referências: Pinecil V2 (USB-C PD, firmware aberto), TS101, Sequre S99; estação T12 (KSGER, Quicko);
Hakko FX-888D se for comprar uma vez. Faixa: R$300–1.200.

Temperatura de trabalho: 300–350 °C com estanho com chumbo; 350–380 °C sem chumbo; acima de 400 °C só
para massa térmica grande.

**Evite:** ferro de 30 W sem controle, pistola de solda (é para encanamento), "estação" cujo botão não
controla temperatura de verdade.

## Pontas

| ponta | uso |
|---|---|
| chanfrada (chisel) 2,4 mm | through-hole, fio, conector; transfere calor |
| chanfrada/curva 1,6 mm | uso geral e SMD grande |
| cônica 0,8 mm | ponto fino, correção; ruim para massa térmica |

Duas pontas cobrem quase tudo: uma chanfrada média e uma fina. **Evite** kit só com cônica fina, é a
causa mais comum de junta fria em conector.

## Estanho

| spec | mínimo | por quê |
|---|---|---|
| liga | Sn63Pb37 (eutética) ou SAC305 | eutética não tem fase pastosa: junta brilha e solidifica de uma vez |
| diâmetro | 0,6–0,8 mm | controle de quantidade; 1 mm+ despeja solda demais |
| fluxo | 2–3%, no-clean, alma de resina | o fluxo da própria solda resolve a maioria dos pontos |

Com chumbo é mais fácil e derrete a 183 °C. Sem chumbo exige ~30 °C mais e mais fluxo. Faixa:
R$40–90 por 100 g.

**Evite:** estanho de 1,5–2 mm, liga com alma ácida (é de encanamento e corrói), liga desconhecida sem
rótulo.

O chumbo não evapora na temperatura de solda (ferve a 1.749 °C); o que sai é fumo de fluxo. Ainda
assim: não coma no bancada e lave as mãos.

## Fluxo

Gel ou caneta no-clean. Referências: MG Chemicals 8341, Amtech NC-559-ASM. Faixa: R$30–80.

Serve para retrabalho, SMD e ponto que não molha. A alma de resina da solda não substitui em todo caso.

**Evite:** fluxo ácido ou de encanamento, pasta de solda usada como fluxo.

## Limpeza

Álcool isopropílico 99% (91% serve) e cotonete/pincel que não solta fiapo. Remove resíduo de fluxo e
ajuda a inspecionar a junta.

**Evite:** álcool 70% (tem água, demora a secar) e acetona em plástico.

## Dessoldagem

| item | spec | uso |
|---|---|---|
| malha dessoldadora | 1,5–2,5 mm, com fluxo | limpar pad e furo |
| sugador | êmbolo | tirar solda de through-hole |

São ferramentas diferentes; as duas são baratas e economizam pad levantado.

## Medição

Multímetro digital com continuidade, teste de diodo, tensão DC e resistência, auto-range. Referências:
UNI-T UT136B+, ANENG AN8008; Fluke 117 se for de uso longo. Faixa: R$150–900.

Continuidade e diodo são o que mais se usa para achar solda fria e curto. **Evite** multímetro sem
continuidade com bipe.

## Apoio e mecânica

| item | spec |
|---|---|
| morsa de placa ou terceira mão | base pesada, braços articulados |
| pinça | antiestática, reta e curva, ponta fina |
| alicate de corte rente | lâmina reta, para perna de componente |
| decapador | 20–30 AWG |
| tapete de silicone | protege a bancada e não escorrega |

**Evite:** tesoura como alicate de corte e pinça de sobrancelha.

## Ventilação e EPI

- Exaustor com filtro de carvão, ou ventilador soprando para a janela.
- Óculos de proteção: perna de componente voa.
- Pulseira antiestática: barata, e o Pico não tem proteção sobrando.

Sem chumbo não significa fumo seguro: o irritante é o fluxo.

## Consumíveis de bancada

Fita Kapton, termorretrátil sortido, fio de silicone 24–26 AWG, headers macho/fêmea, malha, álcool
isopropílico, fluxo. Para os projetos do repo (Pico, Badger), é o que mais falta no meio do trabalho.

## Piso e teto

A coluna "recomendado" é o que comprar sem pensar. Abaixo do piso frustra; acima do teto não muda o
resultado no uso de bancada.

| item | piso | recomendado | teto |
|---|---|---|---|
| estação | Pinecil V2 ou TS101, com fonte PD de 65 W | estação T12 (KSGER, Quicko) | Hakko FX-888D |
| multímetro | ANENG AN8008 | UNI-T UT136B+ | Fluke 117 |
| estanho | liga rotulada 0,6–0,8 mm com fluxo | Sn63Pb37 no-clean | nenhum |
| corte e pinça | aço inox antiestático | Hakko CHP-170 + pinça ESD | Ideal-Tek |
| exaustão | ventilador para a janela | exaustor com filtro de carvão | bancada com duto |

## Ordem de compra (mínimo para começar)

1. Estação com duas pontas (chanfrada média + fina).
2. Estanho 0,6–0,8 mm e fluxo em gel.
3. Malha dessoldadora e sugador.
4. Multímetro com continuidade.
5. Pinça antiestática e alicate de corte rente.
6. Exaustor ou ventilação forçada.

O resto é conveniência; esses seis cobrem through-hole, fio, header e correção de junta.
