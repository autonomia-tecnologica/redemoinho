package stream.redemoinho.painel;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Regra pura do vigia de alertas (sem Android, testável na JVM): dos ids que a API devolve em
 * {@code GET /api/alerts}, quais ainda não foram vistos. A ordem da API (mais novo primeiro) é
 * mantida; ids repetidos na mesma leitura contam uma vez, e ids vazios são ignorados.
 *
 * Na primeira leitura ({@code primed} falso) o histórico inteiro vira visto sem notificar: o
 * aparelho não recebe de uma vez tudo o que já existia.
 *
 * Quem guarda o conjunto de vistos e quando notifica fica fora daqui.
 */
final class AlertWatch {

    private AlertWatch() {}

    /** Ids a notificar nesta leitura, na ordem da API. Antes da primeira leitura, nenhum. */
    static List<String> pending(List<String> ids, Set<String> seen, boolean primed) {
        return primed ? fresh(ids, seen) : new ArrayList<String>();
    }

    static List<String> fresh(List<String> ids, Set<String> seen) {
        Set<String> taken = new HashSet<>(seen);
        List<String> out = new ArrayList<>();
        for (String id : ids) {
            if (id != null && !id.isEmpty() && taken.add(id)) {
                out.add(id);
            }
        }
        return out;
    }
}
