package stream.redemoinho.panel;

/**
 * Sonda de teste (não entra no APK): mapeia severidade e estado para o papel de cor de Luna.
 *
 * Uso: java stream.redemoinho.panel.AlertLevelProbe
 */
public final class AlertLevelProbe {

    private AlertLevelProbe() {}

    public static void main(String[] args) {
        System.out.println("CRITICAL:" + AlertLevel.colorRole("critical", "open"));
        System.out.println("WARNING:" + AlertLevel.colorRole("warning", "open"));
        System.out.println("INFO:" + AlertLevel.colorRole("info", "open"));
        System.out.println("RESOLVED:" + AlertLevel.colorRole("critical", "resolved"));
        System.out.println("ACKNOWLEDGED:" + AlertLevel.colorRole("warning", "acknowledged"));
        System.out.println("UNKNOWN:" + AlertLevel.colorRole("urgente", "open"));
        System.out.println("NULL:" + AlertLevel.colorRole(null, null));
    }
}
