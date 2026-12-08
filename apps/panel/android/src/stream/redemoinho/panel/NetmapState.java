package stream.redemoinho.panel;

/**
 * Enum de apresentação do mapa: papel de cor, glifo, traço e vazado.
 *
 * <p>A API calcula o estado e o app só traduz para o papel da marca. Nenhum limiar ou escolha de cor
 * mora aqui; a mesma tabela serve ao Canvas e ao painel de detalhe, e é testada pela sonda.
 */
final class NetmapState {

    static final String[] STATES = {
        "ok", "warn", "bad", "unknown", "off", "maintenance",
    };

    private NetmapState() {}

    /** Papel do Luna: `ok`, `warn`, `bad`; os estados sem leitura/declarados usam `muted`. */
    static String role(String state) {
        switch (state == null ? "" : state) {
            case "ok":
                return "ok";
            case "warn":
                return "warn";
            case "bad":
                return "bad";
            default:
                return "muted";
        }
    }

    /** Glifo que acompanha a palavra; estado nunca é só cor. */
    static String glyph(String state) {
        switch (state == null ? "" : state) {
            case "ok":
                return "\u2713";
            case "warn":
                return "!";
            case "bad":
                return "\u00d7";
            case "off":
                return "\u2013";
            case "maintenance":
                return "M";
            default:
                return "?";
        }
    }

    /** Traço tracejado do Canvas; `null` desenha linha sólida. */
    static String dash(String state) {
        switch (state == null ? "" : state) {
            case "unknown":
                return "6 4";
            case "maintenance":
                return "2 4";
            default:
                return null;
        }
    }

    /** Corpo vazado para o que não é medido como são. */
    static boolean hollow(String state) {
        return !isSolid(state);
    }

    static boolean isSolid(String state) {
        return "ok".equals(state) || "warn".equals(state) || "bad".equals(state);
    }
}
