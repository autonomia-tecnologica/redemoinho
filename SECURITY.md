# Segurança do Redemoinho

**Segurança é a prioridade do Redemoinho.** Se uma escolha de estética, prazo ou conveniência
conflitar com segurança, a segurança ganha. Este arquivo diz o que o projeto promete, o que ele
recusa e como reportar um problema.

O escopo principal é a **identidade** (marca, design system, ícones, temas, geradores e
instalador). Os consumidores — apps, portal, dotfiles — herdam as invariantes. A infraestrutura da
casa (`hosts/`, `services/`) tem modelo de ameaça próprio e fica fora deste arquivo; ela nunca é
importada pela identidade.

## Modelo de ameaça

| ativo | adversário | vetor | mitigação |
|---|---|---|---|
| SVG de ícone ou logo | asset malicioso, pacote comprometido | `<script>`, `on*`, `<foreignObject>`, referência externa, `data:image`, DOCTYPE/ENTITY | validação que recusa e falha fechado; só geometria e cor |
| tema gerado (Sway, GTK, Firefox, Rofi) | config envenenada | CSS/JS externo, `url(http…)`, `@import` remoto | gerador só emite o que veio de `tokens.json`; sem rede, sem script |
| instalador | processo local sem privilégio | destino symlink para `/usr`, path traversal | destino resolvido e preso a `$HOME`; `--` nos comandos; sem root |
| fonte da verdade | contribuição maliciosa | hex/fonte/URL escondidos, path absoluto, segredo | revisão, testes, manifesto, `gitleaks`, regra de token |
| cadeia de suprimentos | upstream comprometido | logo baixado "na hora", dependência sem pin | sem download no build; origem/licença/commit no manifesto; versão fixa |
| sessão do usuário | app de terceiro | tema que injeta CSS/JS no serviço | tema nativo ou cópia estática; nada de injeção arbitrária |
| segredo | vazamento | `.env`, chave, token em doc ou teste | segredo nunca mora na identidade; varredura de padrão no CI |

O que **não** é confiável: SVG de terceiro, pacote recém-instalado, arquivo em `dist/` editado à
mão, config de app que o usuário colou, e qualquer coisa que peça root. O que **é** confiável: a
fonte revisada em `tokens.json`, `redemoinho.svg` e no manifesto.

## Invariantes

**S1 — Segurança ganha.** Nenhuma mudança entra se enfraquecer uma invariante deste arquivo.

**S2 — Userland, sem escalada.** Identidade e desktop instalam e rodam em `$HOME`. Nada de
`sudo`, `pkexec`, `doas`, unit de sistema, escrita em `/etc` ou `/usr`. Root é assunto da infra,
que não importa a identidade. Ler `/usr/share` para achar o SVG oficial é permitido; escrever não.

**S3 — Segredo nunca entra.** A identidade não guarda `.env`, chave, token, keystore, senha nem
dado da casa. Segredo de máquina mora no repo de dotfiles (`sops`/`age`), fora da identidade.
Relato de vulnerabilidade não leva segredo; redija antes de colar.

**S4 — Asset não executa código.** SVG é geometria, cor e texto vetorial. O validador recusa:
`<script>`, `<foreignObject>`, `<iframe>`, `<canvas>`, `<video>`, `<image>`, `<a>`, `<handler>`,
`<listener>`, `<animate>`, `<animateTransform>`, `<set>`, atributo `on*`, `<!DOCTYPE`, `<!ENTITY`,
`<?xml-stylesheet>`, `data:image`, `data:` em `url()`, `href` externo (`http:`, `https:`, `//`,
`file:`, `ftp:`), `url(http…)`, `@import` e `expression(`.

**S5 — Build sem rede.** Gerar tema, ícone ou instalador não baixa nada. Não há `curl`, `wget`,
`urllib`, `requests`, `socket` nem "atualiza sozinho". Logo de terceiro vem do pacote instalado ou
de um arquivo versionado, com origem e licença no manifesto. Atualizar é um ato explícito e
revisado, não um efeito colateral.

**S6 — Determinismo.** Mesma fonte + mesmo comando = mesmo byte. Sem data, hostname, caminho
absoluto de usuário, número aleatório ou ordem instável. `--check` falha se `dist/` estiver velho.

**S7 — Procedência.** Logo de terceiro é o oficial, vetorial, sem recoloração nem redesenho. Cada
entrada declara `license`, `upstream` e, quando versionada, o `sha256` (obrigatório em `upstream`;
o gerador recusa hash ausente ou diferente). Marca continua do dono; o repo não a relicencia.

**S8 — Falha fechado.** SVG inválido, app sem ícone oficial ou campo faltando no manifesto não
"passa do jeito que dá": é recusado, pulado com aviso ou erro. `--strict` transforma opcional
ausente em erro.

**S9 — Sem injeção de shell.** Scripts usam lista de argumentos, `--` e aspas; nada de `eval`,
`shell=True` ou concatenar entrada em comando. O instalador recusa destino fora de `$HOME`,
inclusive via symlink.

**S10 — Consumidor não vira superfície.** Tema de serviço usa configuração nativa ou cópia
estática; não injeta CSS/JS arbitrário, não mexe em credencial, não abre rota nova. O Authelia, o
Caddy e o firewall continuam donos do acesso.

**S11 — Dependência é FOSS e fixa.** Ferramenta de build (`rsvg-convert`, ImageMagick) é local e
não recebe dado sensível. Nada de fonte, app ou asset fechado. Versão e commit ficam registrados.

**S12 — Revisão contínua.** `brand/tests/test_security.py` roda no `make check`; a política é
revisada quando muda o modelo de ameaça, o gerador ou o instalador.

## SVG: a fronteira

O gerador não executa SVG: ele lê texto, valida e reescreve geometria. Mesmo assim, o SVG gerado
vai ser renderizado por um navegador, um launcher ou um app — por isso a validação é rígida e
falha fechado. O que passa:

- `path`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `g`, `defs`, `use` interno,
  gradiente, `clipPath`, `mask`, `style` sem `@import`/`url()` externo;
- cor original do logo de terceiro, ou navy/moon no que é nosso.

O que não passa: qualquer coisa que possa buscar rede, executar script, abrir link, embutir raster
ou expandir entidade. O parser é conservador de propósito; se um logo oficial usar um recurso
recusado, o caminho é abrir exceção revisada e testada — não afrouxar a regra para todos.

A variante chapada (`symbolic`) não abre exceção: usa `currentColor` no lugar de hex, não leva
placa e passa pelo mesmo validador. Derivar silhueta de logo cheio (`"symbolic": "derive"`) é
opt-in e continua sem rede, sem script e sem referência externa.

## Instalador

- Destino padrão `${XDG_DATA_HOME:-$HOME/.local/share}/icons/Redemoinho`.
- `--dest` é resolvido com `realpath -m` e precisa começar com `$HOME`; symlink para fora é
  recusado.
- `rm -rf` e `cp -a` usam `--`; o alvo é só a pasta `Redemoinho`, nunca `$HOME` inteiro.
- Sem `sudo`. Se a operação exigir root, ela não é identidade: pare e mande para a infra.
- `gtk-update-icon-cache` é opcional e local.

## Consumidores e infra

- `dotfiles` aplica tema no `$HOME`; segredo fica no `sops`, não no tema.
- `apps` e portal copiam SVG/CSS gerados; não recebem script nem URL remota.
- Serviço da casa usa tema nativo quando existe; injeção de CSS é exceção documentada e sem
  credencial. O login continua no Authelia.
- A infra (NAS, VPS, firewall, backup) tem outro dono e outro modelo de ameaça. A identidade não
  cria unit de sistema, não abre porta e não fala com o Caddy.

## Reportar uma vulnerabilidade

Não abra issue pública para falha de segurança. Fale direto com o mantenedor, **Fulano Exemplo**,
pelo canal privado já combinado. Se o repo um dia for público no GitHub, ative o *Private
Vulnerability Reporting* e troque este parágrafo pelo canal dele.

No relato, mande:

- versão/commit e o comando que reproduz;
- o arquivo ou a entrada de manifesto envolvida;
- o impacto (execução, leitura, escrita, negação, vazamento);
- a menor prova de conceito possível, **sem segredo real** (redija token, senha e IP).

O que o projeto se compromete a fazer: confirmar o recebimento, reproduzir, corrigir na `main`,
registrar o teste que impede a volta e avisar quem consome os artefatos. Não há SLA contratual;
há prioridade sobre qualquer trabalho de estética.

Fora do escopo: falha em app de terceiro (Streaming, Firefox etc.), no pacote do Arch, no kernel ou
na infra da casa. Nesses casos, o relato vai para o projeto certo; se o tema for o vetor, ele
continua dentro do escopo.

## Versões suportadas

- `main` é a única linha suportada nesta fase (v0.x, seed).
- Correção de segurança entra na `main` e no próximo artefato gerado.
- Não há LTS nem backport até o repo de identidade existir () e ter release versionada.
- Artefato antigo em `dist/` não é suportado; regenere.

## Testes e comandos

```sh
make -C brand check          # gera/conferem e roda os testes, inclusive segurança
make -C brand test           # só os testes
python3 brand/make_icon_theme.py --check
gitleaks dir --redact .      # aviso de segredo, nunca o valor
```

`brand/tests/test_security.py` cobre: política presente, SVG hostil recusado, ausência de rede nos
scripts da identidade, ausência de segredo de alto sinal, instalador preso a `$HOME` e manifesto
sem caminho absoluto.

## Lacunas conhecidas

1. O validador de SVG é conservador e baseado em texto, não num parser XML completo; um SVG
   exótico pode ser recusado sem ser malicioso. Isso é preferível a aceitar demais.
2. O gerador confia no SVG que o pacote instalou; a fronteira de confiança é o gerenciador de
   pacotes do Arch. Ele valida estrutura, não a origem do pacote.
3. Não há assinatura nem checksum automático do SVG do sistema; hash só entra quando o logo é
   versionado em `desktop/upstream/`.
4. Licença do repo e dos assets ainda está em aberto (bloqueio do ); a política de
   segurança não depende dela, mas a publicação depende.
5. O **launcher Android** () ainda não tem adaptador; quando tiver, herda S2–S10. O menu
   do Sway (Rofi/Fuzzel) é outro assunto e não é o launcher Android.
6. Não há fuzzing contínuo do parser de SVG; é candidato quando o repo de identidade existir.

## Revisão

Revisar este arquivo quando: mudar o gerador de SVG, o instalador, o contrato do **launcher
Android**, a licença, a origem dos logos ou o modelo de ameaça da casa. A regra de ouro continua: **na dúvida,
não executa, não baixa, não pede root e não guarda segredo.**
