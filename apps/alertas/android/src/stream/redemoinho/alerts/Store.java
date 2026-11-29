package stream.redemoinho.alerts;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.Iterator;
import org.json.JSONObject;

/** Estado guardado no aparelho: último heartbeat, se a central está fora, o que já foi mostrado. */
final class Store {
    static final long DEDUPE_MS = 10 * 60 * 1000L;
    private static final String PREFS = "alerts";
    private static final String K_HEARTBEAT = "heartbeat_ms";
    private static final String K_DOWN = "central_down";
    private static final String K_LOGIN = "login_needed";
    private static final String K_SEEN = "seen";
    private static final String K_OAUTH_STATE = "oauth_state";
    private static final String K_OAUTH_VERIFIER = "oauth_verifier";

    private Store() {}

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** true se a chave não apareceu nos últimos 10 min (e a marca como vista). */
    static synchronized boolean firstSeen(Context c, String key, long nowMs) {
        SharedPreferences p = prefs(c);
        try {
            JSONObject seen = new JSONObject(p.getString(K_SEEN, "{}"));
            long cutoff = nowMs - DEDUPE_MS;
            ArrayList<String> old = new ArrayList<>();
            Iterator<String> it = seen.keys();
            while (it.hasNext()) {
                String k = it.next();
                if (seen.optLong(k) < cutoff) old.add(k);
            }
            for (String k : old) seen.remove(k);
            if (seen.has(key)) {
                return false;
            }
            seen.put(key, nowMs);
            p.edit().putString(K_SEEN, seen.toString()).apply();
            return true;
        } catch (Exception e) {
            return true; // estado ruim: prefere mostrar a repetir sumir
        }
    }

    static void setHeartbeat(Context c, long ms) {
        prefs(c).edit().putLong(K_HEARTBEAT, ms).apply();
    }

    static long heartbeat(Context c) {
        return prefs(c).getLong(K_HEARTBEAT, 0L);
    }

    static void setDown(Context c, boolean down) {
        prefs(c).edit().putBoolean(K_DOWN, down).apply();
    }

    static boolean isDown(Context c) {
        return prefs(c).getBoolean(K_DOWN, false);
    }

    /** Entrada em curso: state e verificador PKCE, até a volta do Firefox (commit: antes de abrir o navegador). */
    static void setOauth(Context c, String state, String verifier) {
        prefs(c).edit().putString(K_OAUTH_STATE, state).putString(K_OAUTH_VERIFIER, verifier).commit();
    }

    /** Lê e apaga a entrada em curso: {state, verificador}, ou null se não há. */
    static synchronized String[] takeOauth(Context c) {
        SharedPreferences p = prefs(c);
        String s = p.getString(K_OAUTH_STATE, null);
        String v = p.getString(K_OAUTH_VERIFIER, null);
        p.edit().remove(K_OAUTH_STATE).remove(K_OAUTH_VERIFIER).commit();
        return s == null || v == null ? null : new String[] {s, v};
    }

    static void setLoginNeeded(Context c, boolean needed) {
        prefs(c).edit().putBoolean(K_LOGIN, needed).apply();
    }

    static boolean loginNeeded(Context c) {
        return prefs(c).getBoolean(K_LOGIN, false);
    }
}
