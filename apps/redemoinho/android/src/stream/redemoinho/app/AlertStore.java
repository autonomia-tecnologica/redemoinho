package stream.redemoinho.app;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.HashSet;
import java.util.Set;

/**
 * Estado do vigia no aparelho: se a primeira leitura do histórico já foi feita e quais ids já foram
 * vistos (a última leitura bem-sucedida). Ids de alerta não são segredo, então ficam em preferências
 * comuns; o certificado e as chaves continuam no Keystore.
 */
final class AlertStore {

    private static final String PREFS = "redemoinho-alerts";
    private static final String K_PRIMED = "primed";
    private static final String K_SEEN = "seen";

    private AlertStore() {}

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean primed(Context context) {
        return prefs(context).getBoolean(K_PRIMED, false);
    }

    static Set<String> seen(Context context) {
        Set<String> stored = prefs(context).getStringSet(K_SEEN, null);
        return stored == null ? new HashSet<String>() : new HashSet<>(stored);
    }

    /** Troca o conjunto de vistos pelo da leitura e marca a primeira leitura como feita. */
    static synchronized void save(Context context, Set<String> seen) {
        prefs(context).edit()
                .putBoolean(K_PRIMED, true)
                .putStringSet(K_SEEN, new HashSet<>(seen))
                .apply();
    }
}
