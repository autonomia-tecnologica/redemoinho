package stream.redemoinho.alerts;

import android.accounts.Account;
import android.accounts.AccountAuthenticatorResponse;
import android.accounts.AccountManager;
import android.content.Context;
import android.os.Bundle;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * SSO pelo Authelia: código + PKCE S256 com PAR (o Firefox faz o login, já logado no Authelia), a conta
 * "Redemoinho" no Android e o access token renovado pelo refresh guardado na conta. O refresh gira a cada
 * uso: quem o recebe grava o novo na hora.
 */
final class Oauth {
    static final String ACCOUNT_TYPE = "stream.redemoinho";
    static final String ACCOUNT_NAME = "Redemoinho";
    static final String TOKEN_TYPE = "stream.redemoinho.access";
    static final String USERDATA_EXPIRES = "access_expires_ms";
    static final String FIREFOX = "org.mozilla.firefox";
    static final String CLIENT_ID = Config.OAUTH_CLIENT_ID;
    static final String REDIRECT_URI = Config.OAUTH_REDIRECT_URI;
    static final String SCOPE = Config.OAUTH_SCOPE;
    static final String[] AUDIENCES = Config.OAUTH_AUDIENCES;
    private static final String PAR_URL = Config.AUTH_BASE + "/api/oidc/pushed-authorization-request";
    private static final String AUTHZ_URL = Config.AUTH_BASE + "/api/oidc/authorization";
    private static final String TOKEN_URL = Config.AUTH_BASE + "/api/oidc/token";
    private static final long SKEW_MS = 60000L;
    private static final int TIMEOUT_MS = 15000;
    private static final SecureRandom RNG = new SecureRandom();

    /** Resposta de pedido que o Authelia recusou (400/401): o código ou o refresh não valem mais. */
    static final class Rejected extends IOException {
        Rejected(int code) {
            super("recusado (http " + code + ")");
        }
    }

    /** Pedido de entrada em curso: o estado e o verificador ficam no app até a volta do Firefox. */
    static final class Flow {
        final String state;
        final String verifier;
        final String url;

        Flow(String state, String verifier, String url) {
            this.state = state;
            this.verifier = verifier;
            this.url = url;
        }
    }

    /** Quem pediu a conta (Configurações > Contas); null quando a entrada veio do app ou da notificação. */
    static volatile AccountAuthenticatorResponse pendingResponse;

    private Oauth() {}

    /** PAR: manda o pedido ao Authelia e devolve a URL de autorização (só o request_uri vai no navegador). */
    static Flow startPar() throws IOException {
        String verifier = random(32);
        String state = random(16);
        // A audience só casa com a URL exata; o resource (RFC 8707) casa por prefixo de caminho, e é
        // ele que deixa o Bearer valer em /alerts/json etc. (testado num Authelia 4.39.28 local). Uma
        // de cada por serviço: ntfy (notificações) e metrics (tela de máquinas, ).
        java.util.List<String> kv = new java.util.ArrayList<>(java.util.Arrays.asList(
                "client_id", CLIENT_ID,
                "response_type", "code",
                "response_mode", "form_post",
                "redirect_uri", REDIRECT_URI,
                "scope", SCOPE));
        for (String a : AUDIENCES) {
            kv.add("audience");
            kv.add(a);
            kv.add("resource");
            kv.add(a);
        }
        kv.addAll(java.util.Arrays.asList(
                "state", state,
                "code_challenge", challenge(verifier),
                "code_challenge_method", "S256"));
        String body = form(kv.toArray(new String[0]));
        try {
            JSONObject j = post(PAR_URL, body);
            String requestUri = j.getString("request_uri");
            return new Flow(state, verifier,
                    AUTHZ_URL + "?client_id=" + enc(CLIENT_ID) + "&request_uri=" + enc(requestUri));
        } catch (JSONException e) {
            throw new IOException("resposta do PAR inválida");
        }
    }

    /** Volta do Firefox: troca o código (com o verificador) e cria ou atualiza a conta. */
    static synchronized void complete(Context c, String code, String verifier) throws IOException {
        JSONObject j;
        try {
            j = post(TOKEN_URL, form(
                    "grant_type", "authorization_code",
                    "code", code,
                    "redirect_uri", REDIRECT_URI,
                    "client_id", CLIENT_ID,
                    "code_verifier", verifier));
            String access = j.getString("access_token");
            String refresh = j.getString("refresh_token");
            AccountManager am = AccountManager.get(c);
            Account acc = new Account(ACCOUNT_NAME, ACCOUNT_TYPE);
            if (!am.addAccountExplicitly(acc, refresh, null)) {
                am.setPassword(acc, refresh);
            }
            am.setUserData(acc, USERDATA_EXPIRES, String.valueOf(expiresAt(j)));
            am.setAuthToken(acc, TOKEN_TYPE, access);
        } catch (JSONException e) {
            throw new IOException("resposta do token inválida");
        }
    }

    /**
     * Access token válido da conta: o que está em cache, ou um novo pelo refresh (e o refresh novo é
     * gravado). Null se o Authelia recusou o refresh (é preciso entrar de novo); IOException se não
     * houve resposta (rede, Tailscale).
     */
    static synchronized String accessToken(Context c, Account acc) throws IOException {
        AccountManager am = AccountManager.get(c);
        String cached = am.peekAuthToken(acc, TOKEN_TYPE);
        if (cached != null && !TokenLife.needsRefresh(expires(am, acc), System.currentTimeMillis(), SKEW_MS)) {
            return cached;
        }
        String refresh = am.getPassword(acc);
        if (refresh == null || refresh.isEmpty()) {
            return null;
        }
        JSONObject j;
        try {
            j = post(TOKEN_URL, form(
                    "grant_type", "refresh_token",
                    "refresh_token", refresh,
                    "client_id", CLIENT_ID));
        } catch (Rejected r) {
            return null;
        }
        try {
            String access = j.getString("access_token");
            String next = j.optString("refresh_token", "");
            if (!next.isEmpty()) {
                am.setPassword(acc, next); // o Authelia girou o refresh: grava antes de qualquer outra coisa
            }
            long at = expiresAt(j);
            am.setUserData(acc, USERDATA_EXPIRES, String.valueOf(at));
            am.setAuthToken(acc, TOKEN_TYPE, access);
            return access;
        } catch (JSONException e) {
            throw new IOException("resposta do refresh inválida");
        }
    }

    /** Avisa quem pediu a conta (Configurações > Contas) que ela está pronta. */
    static void answerPending(Account acc) {
        AccountAuthenticatorResponse r = pendingResponse;
        pendingResponse = null;
        if (r == null) {
            return;
        }
        Bundle b = new Bundle();
        b.putString(AccountManager.KEY_ACCOUNT_NAME, acc.name);
        b.putString(AccountManager.KEY_ACCOUNT_TYPE, acc.type);
        r.onResult(b);
    }

    static Account account(Context c) {
        Account[] all = AccountManager.get(c).getAccountsByType(ACCOUNT_TYPE);
        return all.length == 0 ? null : all[0];
    }

    /** Sessão perto do fim (o stream aberto renova antes de vencer, sem esperar um 401). */
    static boolean nearExpiry(Context c) {
        Account acc = account(c);
        if (acc == null) {
            return false;
        }
        return TokenLife.needsRefresh(expires(AccountManager.get(c), acc), System.currentTimeMillis(), SKEW_MS);
    }

    private static long expiresAt(JSONObject j) {
        return System.currentTimeMillis() + j.optLong("expires_in", 3600L) * 1000L;
    }

    private static long expires(AccountManager am, Account acc) {
        try {
            return Long.parseLong(am.getUserData(acc, USERDATA_EXPIRES));
        } catch (RuntimeException e) {
            return 0L;
        }
    }

    private static JSONObject post(String url, String body) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        try {
            c.setRequestMethod("POST");
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(TIMEOUT_MS);
            c.setReadTimeout(TIMEOUT_MS);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            c.setRequestProperty("Accept", "application/json");
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(bytes.length);
            try (OutputStream o = c.getOutputStream()) {
                o.write(bytes);
            }
            int code = c.getResponseCode();
            if (code == 400 || code == 401) {
                throw new Rejected(code); // sem corpo no log: pode ter código ou token
            }
            if (code != 200 && code != 201) {
                throw new IOException("http " + code);
            }
            return new JSONObject(new String(readAll(c.getInputStream()), StandardCharsets.UTF_8));
        } catch (JSONException e) {
            throw new IOException("json inválido");
        } finally {
            c.disconnect();
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        try (InputStream is = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = is.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        }
    }

    static String form(String... kv) throws IOException {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < kv.length; i += 2) {
            if (sb.length() > 0) {
                sb.append('&');
            }
            sb.append(enc(kv[i])).append('=').append(enc(kv[i + 1]));
        }
        return sb.toString();
    }

    private static String enc(String s) throws IOException {
        return URLEncoder.encode(s, "UTF-8");
    }

    private static String random(int bytes) {
        byte[] b = new byte[bytes];
        RNG.nextBytes(b);
        return Base64.encodeToString(b, Base64.URL_SAFE | Base64.NO_PADDING | Base64.NO_WRAP);
    }

    /** code_challenge do PKCE S256: BASE64URL(SHA256(verificador)). */
    private static String challenge(String verifier) throws IOException {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(verifier.getBytes(StandardCharsets.US_ASCII));
            return Base64.encodeToString(d, Base64.URL_SAFE | Base64.NO_PADDING | Base64.NO_WRAP);
        } catch (NoSuchAlgorithmException e) {
            throw new IOException("sem SHA-256");
        }
    }
}
