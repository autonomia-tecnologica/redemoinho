package stream.redemoinho.panel;

import android.content.Context;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Cliente da API do painel: o único serviço que o app nativo alcança.
 *
 * Todas as rotas usam TLS; as de aparelho levam o certificado do Keystore via {@link Tls}, e o
 * enrollment fala sem certificado (o nonce é a capacidade). O corpo é JSON e o teto de resposta é
 * pequeno: status, histórico de alertas e a fila de enrollment.
 */
final class Api {

    static final class Error extends IOException {
        final int code;

        Error(String path, int code) {
            super("HTTP " + code + " em " + path);
            this.code = code;
        }
    }

    static final class Reply {
        final int code;
        final JSONObject body;

        Reply(int code, JSONObject body) {
            this.code = code;
            this.body = body;
        }
    }

    private static final int TIMEOUT_MS = 10_000;

    private final String base;
    private final SSLContext tls;

    Api(String base, SSLContext tls) {
        this.base = base;
        this.tls = tls;
    }

    Reply status() throws IOException, JSONException {
        return get("/api/status");
    }

    Reply netmap() throws IOException, JSONException {
        return get("/api/netmap");
    }

    Reply alerts(int limit) throws IOException, JSONException {
        return get("/api/alerts?limit=" + limit);
    }

    Reply enroll(JSONObject body) throws IOException, JSONException {
        return send("POST", "/api/enroll", body);
    }

    Reply enrollment(String nonce) throws IOException, JSONException {
        return get("/api/enroll/" + nonce);
    }

    Reply get(String path) throws IOException, JSONException {
        return send("GET", path, null);
    }

    private Reply send(String method, String path, JSONObject payload)
            throws IOException, JSONException {
        HttpsURLConnection connection = (HttpsURLConnection) new URL(base + path).openConnection();
        connection.setSSLSocketFactory(tls.getSocketFactory());
        connection.setConnectTimeout(TIMEOUT_MS);
        connection.setReadTimeout(TIMEOUT_MS);
        connection.setRequestMethod(method);
        connection.setInstanceFollowRedirects(false);  // o app não sai do host da API
        connection.setRequestProperty("Accept", "application/json");
        try {
            if (payload != null) {
                byte[] raw = payload.toString().getBytes(StandardCharsets.UTF_8);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json");
                connection.setFixedLengthStreamingMode(raw.length);
                try (OutputStream out = connection.getOutputStream()) {
                    out.write(raw);
                }
            }
            int code = connection.getResponseCode();
            InputStream in = code >= HttpURLConnection.HTTP_BAD_REQUEST
                    ? connection.getErrorStream() : connection.getInputStream();
            String text = in == null ? "" : read(in);
            JSONObject body = text.isEmpty() ? new JSONObject() : new JSONObject(text);
            return new Reply(code, body);
        } finally {
            connection.disconnect();
        }
    }

    /** CA pública do painel embarcada no build; null pede a confiança do sistema. */
    static InputStream ca(Context context) {
        try (InputStream raw = context.getResources().openRawResource(R.raw.ca)) {
            byte[] bytes = readBytes(raw);
            String text = new String(bytes, StandardCharsets.UTF_8);
            return text.contains("BEGIN CERTIFICATE")
                    ? new ByteArrayInputStream(bytes) : null;
        } catch (IOException e) {
            return null;
        }
    }

    private static String read(InputStream in) throws IOException {
        return new String(readBytes(in), StandardCharsets.UTF_8);
    }

    private static byte[] readBytes(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int read = in.read(buffer); read > 0; read = in.read(buffer)) {
            out.write(buffer, 0, read);
        }
        in.close();
        return out.toByteArray();
    }
}
