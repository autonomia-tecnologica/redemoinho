package stream.redemoinho.painel;

/**
 * Sonda de teste (não entra no APK): mapeia cada nível de texto da API.
 *
 * Uso: java stream.redemoinho.painel.AlertLevelProbe
 */
public final class AlertLevelProbe {

    private AlertLevelProbe() {}

    public static void main(String[] args) {
        System.out.println("MIN:" + AlertLevel.rank("min"));
        System.out.println("LOW:" + AlertLevel.rank("low"));
        System.out.println("DEFAULT:" + AlertLevel.rank("default"));
        System.out.println("HIGH:" + AlertLevel.rank("high"));
        System.out.println("MAX:" + AlertLevel.rank("max"));
        System.out.println("UNKNOWN:" + AlertLevel.rank("urgente"));
        System.out.println("NULL:" + AlertLevel.rank(null));
    }
}
