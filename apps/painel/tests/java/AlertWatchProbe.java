package stream.redemoinho.painel;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;

/**
 * Sonda de teste (não entra no APK): roda a regra do vigia sobre casos fixos.
 *
 * Uso: java stream.redemoinho.painel.AlertWatchProbe
 */
public final class AlertWatchProbe {

    private AlertWatchProbe() {}

    public static void main(String[] args) {
        System.out.println("NEW:" + AlertWatch.fresh(
                Arrays.asList("c", "b", "a"), new HashSet<>(Arrays.asList("b"))));
        System.out.println("EMPTY:" + AlertWatch.fresh(
                Collections.<String>emptyList(), new HashSet<>(Arrays.asList("x"))));
        System.out.println("DUP:" + AlertWatch.fresh(
                Arrays.asList("a", "a", "", "b"), new HashSet<String>()));
        System.out.println("NULL:" + AlertWatch.fresh(
                Arrays.asList("a", null), new HashSet<String>()));
        System.out.println("SEEN_UNCHANGED:" + AlertWatch.fresh(
                Arrays.asList("a"), new HashSet<>(Arrays.asList("a", "z"))));
        System.out.println("UNPRIMED:" + AlertWatch.pending(
                Arrays.asList("a", "b"), new HashSet<String>(), false));
        System.out.println("PRIMED:" + AlertWatch.pending(
                Arrays.asList("c", "a"), new HashSet<>(Arrays.asList("a")), true));
    }
}
