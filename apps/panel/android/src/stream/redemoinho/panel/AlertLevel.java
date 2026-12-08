package stream.redemoinho.panel;

/**
 * Cor derivada do alerta: projeção de `severity` e `state`, nunca um nível guardado.
 * Puro, sem Android, testável na JVM; o app traduz o papel para a paleta de Luna.
 */
final class AlertLevel {

    private AlertLevel() {}

    /** Papel de cor de Luna: critical=bad, warning=warn, info=accent, resolved=muted. */
    static String colorRole(String severity, String state) {
        if ("resolved".equals(state)) {
            return "muted";
        }
        if ("critical".equals(severity)) {
            return "bad";
        }
        if ("warning".equals(severity)) {
            return "warn";
        }
        if ("info".equals(severity)) {
            return "accent";
        }
        return "muted";
    }
}
