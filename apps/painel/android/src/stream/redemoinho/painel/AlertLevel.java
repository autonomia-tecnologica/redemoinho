package stream.redemoinho.painel;

/**
 * Nível do alerta como a API o devolve (texto, do mapa de prioridades do ntfy) e a escala de 1 a 5
 * que a aba usa para cor e rótulo. Puro, sem Android, testável na JVM.
 */
final class AlertLevel {

    static final int MIN = 1;
    static final int LOW = 2;
    static final int DEFAULT = 3;
    static final int HIGH = 4;
    static final int MAX = 5;

    private AlertLevel() {}

    /** Texto "min", "low", "default", "high" ou "max" vira 1 a 5; ausente ou desconhecido vale o padrão. */
    static int rank(String level) {
        if (level == null) {
            return DEFAULT;
        }
        switch (level) {
            case "min":
                return MIN;
            case "low":
                return LOW;
            case "high":
                return HIGH;
            case "max":
                return MAX;
            default:
                return DEFAULT;
        }
    }
}
