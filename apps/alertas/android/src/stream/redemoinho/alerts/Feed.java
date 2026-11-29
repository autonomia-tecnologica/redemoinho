package stream.redemoinho.alerts;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Pedidos HTTP do app (HttpURLConnection). Sem redirecionamento: o 302 para o auth é o aviso de login.
 * Com token, manda Authorization: Bearer (o Caddy da casa troca pelo token interno do ntfy).
 */
final class Feed {
    static final int CONNECT_MS = 15000;
    static final int POLL_READ_MS = 20000;
    static final int STREAM_READ_MS = 120000; // o ntfy manda keepalive a cada ~30 s

    private Feed() {}

    static HttpURLConnection get(String url, String token, boolean stream) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(CONNECT_MS);
        c.setReadTimeout(stream ? STREAM_READ_MS : POLL_READ_MS);
        c.setRequestProperty("Accept", "application/json");
        if (token != null) {
            c.setRequestProperty("Authorization", "Bearer " + token);
        }
        return c;
    }

    /** 401, ou redirecionamento para o portal do Authelia: a sessão venceu ou nunca existiu. */
    static boolean needsLogin(HttpURLConnection c, int code) {
        if (code == 401) {
            return true;
        }
        if (code >= 300 && code < 400) {
            String loc = c.getHeaderField("Location");
            return loc != null && loc.contains(Config.AUTH_HOST);
        }
        return false;
    }
}
