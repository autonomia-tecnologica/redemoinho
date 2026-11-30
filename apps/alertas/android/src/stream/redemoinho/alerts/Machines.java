package stream.redemoinho.alerts;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Estado das máquinas, lido do hub do Beszel (GET /api/collections/systems/records). Puro, sem Android:
 * o parse e as regras de cor e de tempo ficam aqui, testados na JVM.
 *
 * Campos do hub (info, o resumo do sistema): cpu, mp (RAM %), dp (disco %), dt (temperatura do painel,
 * ausente sem sensor), status (up, down, paused, pending) e updated (último contato).
 */
final class Machines {
    static final int OK = 0;
    static final int WARN = 1;
    static final int BAD = 2;

    /** Faixas de cor. Os limites de alerta (CPU/RAM 90, disco 85, temperatura 80) são os do Beszel (services/beszel). */
    static final double CPU_WARN = 75, CPU_BAD = 90;
    static final double RAM_WARN = 75, RAM_BAD = 90;
    static final double DISK_WARN = 75, DISK_BAD = 85;
    static final double TEMP_WARN = 70, TEMP_BAD = 80;

    private Machines() {}

    static final class Machine {
        final String name;
        final String status;
        final Double cpu;
        final Double ram;
        final Double disk;
        final Double temp;
        /** Último contato com o agente, em ms desde a época; 0 se o hub não disse. */
        final long updatedMs;

        Machine(String name, String status, Double cpu, Double ram, Double disk, Double temp, long updatedMs) {
            this.name = name;
            this.status = status;
            this.cpu = cpu;
            this.ram = ram;
            this.disk = disk;
            this.temp = temp;
            this.updatedMs = updatedMs;
        }

        boolean up() {
            return "up".equals(status);
        }

        boolean paused() {
            return "paused".equals(status);
        }
    }

    /**
     * Lê a lista do hub. Ordem: a de {@code order} (nomes), depois as outras pelo nome. Lança
     * IllegalArgumentException se o JSON não tem a forma do hub.
     */
    static List<Machine> parse(String json, String[] order) {
        Object raiz = Json.parse(json);
        if (!(raiz instanceof Map)) {
            throw new IllegalArgumentException("hub: resposta sem objeto");
        }
        Object items = ((Map<?, ?>) raiz).get("items");
        if (!(items instanceof List)) {
            throw new IllegalArgumentException("hub: sem items");
        }
        List<Machine> out = new ArrayList<>();
        for (Object o : (List<?>) items) {
            Map<?, ?> r = (Map<?, ?>) o;
            Map<?, ?> info = r.get("info") instanceof Map ? (Map<?, ?>) r.get("info") : Map.of();
            out.add(new Machine(
                    texto(r.get("name")),
                    texto(r.get("status")),
                    numero(info.get("cpu")),
                    numero(info.get("mp")),
                    numero(info.get("dp")),
                    numero(info.get("dt")),
                    instante(texto(r.get("updated")))));
        }
        out.sort((a, b) -> {
            int ra = rank(a.name, order), rb = rank(b.name, order);
            return ra != rb ? Integer.compare(ra, rb) : a.name.compareTo(b.name);
        });
        return out;
    }

    private static int rank(String nome, String[] order) {
        for (int i = 0; i < order.length; i++) {
            if (order[i].equals(nome)) {
                return i;
            }
        }
        return order.length;
    }

    /** Cor de uma barra: OK abaixo de warn, WARN de warn até bad (exclusive), BAD a partir de bad. */
    static int level(double pct, double warn, double bad) {
        if (pct >= bad) {
            return BAD;
        }
        return pct >= warn ? WARN : OK;
    }

    /** "agora", "há 5 min", "há 3 h", "há 2 dias"; "sem registro" se o hub não disse quando. */
    static String ago(long agoraMs, long quandoMs) {
        if (quandoMs <= 0) {
            return "sem registro";
        }
        long min = Math.max(0, (agoraMs - quandoMs) / 60000L);
        if (min < 1) {
            return "agora";
        }
        if (min < 60) {
            return "há " + min + " min";
        }
        long h = min / 60;
        if (h < 24) {
            return "há " + h + " h";
        }
        long d = h / 24;
        return "há " + d + (d == 1 ? " dia" : " dias");
    }

    private static String texto(Object o) {
        return o instanceof String ? (String) o : "";
    }

    private static Double numero(Object o) {
        return o instanceof Double ? (Double) o : null;
    }

    private static long instante(String pb) {
        if (pb.isEmpty()) {
            return 0;
        }
        try {
            // O hub manda "2026-11-30 08:57:24.804Z"; o ISO pede o T.
            return Instant.parse(pb.replace(' ', 'T')).toEpochMilli();
        } catch (RuntimeException e) {
            return 0;
        }
    }
}
