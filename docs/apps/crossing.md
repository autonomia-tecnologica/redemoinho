# crossing

Teclado e mouse compartilhados entre o desktop Linux e o MacBook, sem instalar nada na máquina
gerenciada. O MacBook vê um teclado e um mouse USB comuns; a troca é feita por um Raspberry Pi Pico W
que emula o HID.

## Motivo do desenho

- HID virtual por software exige entitlement restrito no macOS 26 (`IOHIDUserDevice`); não é opção.
- Instalar agente na máquina corporativa é bloqueado por política e por MDM.
- Um gadget USB HID é apenas um teclado para o alvo: não há software, driver nem permissão.
- Mouse absoluto (X/Y em 0..32767) elimina a aceleração de ponteiro do macOS: a posição é comandada,
  não estimada a partir de deltas relativos.

## Partes

| parte | caminho |
|---|---|
| firmware CircuitPython do Pico W | `firmware/` |
| daemon Linux (`evdev`, borda, TCP), fase 2 | `linux/` (a criar) |
| superfície: módulo da Waybar + comando do `tools/redemoinho-cli`, fase 2 | `linux/` (a criar) |

## Fases

1. **Gate (atual).** Provar que o macOS 26 aceita o descritor absoluto e posiciona o cursor 1:1.
   Código em `firmware/`.
2. **Servidor.** O Pico W recebe eventos por TCP na rede local; o daemon em `linux/` captura com
   `evdev`, detecta a borda do desktop e decide para onde o evento vai.
3. **Plano B.** Se o gate falhar: mouse relativo com a aceleração desligada no Tahoe
   (Ajustes do Sistema → Mouse → Avançado → Aceleração de Ponteiro).

## Hardware

| item | observação |
|---|---|
| Raspberry Pi Pico W (RP2040) | ~R$60; o Pico 2 W também roda CircuitPython |
| hub USB-C → USB-A | obrigatório no MacBook Pro 14" (só USB-C); no M2 a conexão USB-C direta falha |

## Gate

1. Gravar CircuitPython no Pico W.
2. Copiar `firmware/boot.py` e `firmware/code.py` para a raiz do `CIRCUITPY`.
3. Conectar ao Mac pelo hub e aprovar o acessório em Ajustes → Privacidade e Segurança → Acessórios.
4. `hidutil list` no Mac confirma o dispositivo.
5. O cursor deve saltar para os 9 pontos da grade, sem inércia, e clicar em cada um.

Se o cursor andar em passos pequenos ou deslizar, o descritor foi tratado como relativo: trocar a
collection para Digitizer/Pen (`0x0D/0x02`) antes de qualquer outra mudança.

## Limites conhecidos

- As frações mapeiam para a união de todas as telas; sem monitor externo, 0 e 32767 são os cantos.
- O Pico W só usa Wi-Fi 2.4 GHz; porta USB 3.0 do hub irradia ruído nessa faixa.
- Hub com fonte própria mantém o Pico ligado durante o sleep do Mac; hub bus-powered reinicia o Pico.
- A aprovação de acessório é por dispositivo; máquina bloqueada não aprova.
