package stream.redemoinho.alerts;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.time.Instant;
import java.util.List;

/**
 * Teste puro (JVM, sem Android) do parse do hub (Machines e Json) com fixture real (tests/fixtures/systems.json,
 * sem segredo: IPs e ids de usuário trocados). Rodar do diretório do app: ver README ("Testes na JVM").
 * Sai com 1 se algum critério falhar.
 */
public final class MachinesTest {
    private static int falhas = 0;
    private static int testes = 0;

    private static void confere(String nome, Object esperado, Object obtido) {
        testes++;
        boolean ok = esperado == null ? obtido == null : esperado.equals(obtido);
        if (!ok) {
            falhas++;
            System.out.println("FALHOU: " + nome + " (esperado " + esperado + ", obtido " + obtido + ")");
        } else {
            System.out.println("ok: " + nome);
        }
    }

    private static void lanca(String nome, String texto) {
        testes++;
        try {
            Machines.parse(texto, ORDEM);
            falhas++;
            System.out.println("FALHOU: " + nome + " (aceitou o texto)");
        } catch (IllegalArgumentException e) {
            System.out.println("ok: " + nome);
        }
    }

    private static boolean jsonFalha(String texto) {
        try {
            Json.parse(texto);
            return false;
        } catch (IllegalArgumentException e) {
            return true;
        }
    }

    private static final String[] ORDEM = {"nas", "desktop", "vps"};

    public static void main(String[] args) throws Exception {
        String caminho = args.length > 0 ? args[0] : "tests/fixtures/systems.json";
        String fixture = new String(Files.readAllBytes(Paths.get(caminho)), StandardCharsets.UTF_8);

        // Ordem: nas, desktop, vps (a de config.json), não a do hub
        List<Machines.Machine> m = Machines.parse(fixture, ORDEM);
        confere("três máquinas do hub", 3, m.size());
        confere("ordem: nas primeiro", "nas", m.get(0).name);
        confere("ordem: desktop no meio", "desktop", m.get(1).name);
        confere("ordem: vps por último", "vps", m.get(2).name);

        Machines.Machine nas = m.get(0);
        confere("nas no ar", true, nas.up());
        confere("nas CPU", 1.12, nas.cpu);
        confere("nas RAM", 57.72, nas.ram);
        confere("nas disco", 56.04, nas.disk);
        confere("nas temperatura do painel", 38.0, nas.temp);
        confere("nas último contato (ms)",
                Instant.parse("2026-11-30T08:59:46.172Z").toEpochMilli(), nas.updatedMs);

        Machines.Machine desktop = m.get(1);
        confere("desktop temperatura", 69.85, desktop.temp);

        Machines.Machine vps = m.get(2);
        confere("vps sem sensor: temperatura nula", null, vps.temp);
        confere("vps CPU", 0.96, vps.cpu);

        // Desligado: o hub manda status "down"; o app mostra fora
        String fora = fixture.replace("\"status\": \"up\"", "\"status\": \"down\"");
        List<Machines.Machine> f = Machines.parse(fora, ORDEM);
        confere("status down conta como fora", false, f.get(0).up());
        confere("status down não é pausada", false, f.get(0).paused());
        String pausa = fixture.replace("\"status\": \"up\"", "\"status\": \"paused\"");
        confere("status paused é pausada", true, Machines.parse(pausa, ORDEM).get(0).paused());

        // Sem a lista de ordem: pelo nome
        List<Machines.Machine> porNome = Machines.parse(fixture, new String[0]);
        confere("sem ordem: por nome (desktop, nas, vps)", "desktop,nas,vps",
                porNome.get(0).name + "," + porNome.get(1).name + "," + porNome.get(2).name);

        // Forma inesperada: erro, não tela vazia em silêncio
        lanca("hub sem items é erro", "{\"page\": 1}");
        lanca("resposta que não é objeto é erro", "[1, 2]");
        lanca("JSON truncado é erro", "{\"items\": [");
        confere("JSON truncado: erro de leitura", true, jsonFalha("{\"items\": ["));

        // Limites de cor (faixas de Machines)
        confere("CPU 50% verde", Machines.OK, Machines.level(50, Machines.CPU_WARN, Machines.CPU_BAD));
        confere("CPU 75% âmbar", Machines.WARN, Machines.level(75, Machines.CPU_WARN, Machines.CPU_BAD));
        confere("CPU 89,9% âmbar", Machines.WARN, Machines.level(89.9, Machines.CPU_WARN, Machines.CPU_BAD));
        confere("CPU 90% vermelho", Machines.BAD, Machines.level(90, Machines.CPU_WARN, Machines.CPU_BAD));
        confere("disco 85% vermelho (limite do alerta)", Machines.BAD,
                Machines.level(85, Machines.DISK_WARN, Machines.DISK_BAD));
        confere("temperatura 69,85 °C verde (abaixo de 70)", Machines.OK,
                Machines.level(69.85, Machines.TEMP_WARN, Machines.TEMP_BAD));
        confere("temperatura 72 °C âmbar", Machines.WARN,
                Machines.level(72, Machines.TEMP_WARN, Machines.TEMP_BAD));
        confere("temperatura 38 °C verde", Machines.OK,
                Machines.level(38, Machines.TEMP_WARN, Machines.TEMP_BAD));

        // Tempo relativo
        long agora = Instant.parse("2026-11-30T09:00:00Z").toEpochMilli();
        confere("visto agora", "agora", Machines.ago(agora, agora - 20_000));
        confere("visto há 5 min", "há 5 min", Machines.ago(agora, agora - 5 * 60_000L));
        confere("visto há 3 h", "há 3 h", Machines.ago(agora, agora - 3 * 3_600_000L));
        confere("visto há 1 dia", "há 1 dia", Machines.ago(agora, agora - 25 * 3_600_000L));
        confere("visto há 2 dias", "há 2 dias", Machines.ago(agora, agora - 49 * 3_600_000L));
        confere("sem registro", "sem registro", Machines.ago(agora, 0));

        // JSON: escapes e aninhamento
        confere("escape \\u no nome", "é", ((java.util.Map<?, ?>) Json.parse("{\"n\":\"\\u00e9\"}")).get("n"));
        confere("array aninhado", 2, ((List<?>) ((List<?>) Json.parse("[[1],[2,3]]")).get(1)).size());

        System.out.println(testes + " testes, " + falhas + " falhas");
        System.exit(falhas == 0 ? 0 : 1);
    }
}
