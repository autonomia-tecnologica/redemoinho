package stream.redemoinho.alerts;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.AuthenticatorException;
import android.accounts.OperationCanceledException;
import android.content.Context;
import android.os.Bundle;
import java.io.IOException;
import java.net.HttpURLConnection;

/**
 * Sessão da central: o access token (Bearer) da conta "Redemoinho". Com customTokens, o AccountManager
 * sempre chama o Authenticator, e Oauth.accessToken decide cache ou refresh. Sem conta ou com o refresh
 * recusado, a sessão está vencida: avisa "Entrar de novo".
 */
final class Session {
    private Session() {}

    /**
     * Token Bearer para o ntfy da casa. Null: sem conta, ou o Authelia recusou o refresh (entrar de novo).
     * IOException: sem resposta do Authelia (rede, Tailscale); não é sessão vencida.
     */
    static String token(Context c) throws IOException {
        Account acc = Oauth.account(c);
        if (acc == null) {
            return null;
        }
        try {
            Bundle b = AccountManager.get(c)
                    .getAuthToken(acc, Oauth.TOKEN_TYPE, null, false, null, null)
                    .getResult();
            return b == null ? null : b.getString(AccountManager.KEY_AUTHTOKEN);
        } catch (OperationCanceledException | AuthenticatorException e) {
            throw new IOException("conta indisponível", e);
        }
    }

    /**
     * Abre o recurso do NAS com o Bearer (stream ou leitura). Negado (401, ou 302 para o auth): invalida o
     * token, pega outro (refresh) e tenta de novo, até TokenLife.MAX_ATTEMPTS. Devolve null se o Authelia recusou
     * o refresh (sessão vencida: entrar de novo). IOException: sem resposta, ou o NAS segue negando.
     */
    static HttpURLConnection open(Context c, String url, boolean stream) throws IOException {
        for (int attempt = 0; ; attempt++) {
            String token = token(c);
            if (token == null) {
                return null;
            }
            HttpURLConnection con = Feed.get(url, token, stream);
            int code = con.getResponseCode();
            boolean denied = Feed.needsLogin(con, code);
            if (!denied && code == 200) {
                return con;
            }
            con.disconnect();
            if (!TokenLife.shouldRetry(denied, attempt)) {
                throw new IOException(denied ? "NAS negou a sessão renovada" : "http " + code);
            }
            invalidate(c, token);
        }
    }

    /** Tira o token do cache: o próximo getAuthToken renova pelo refresh. */
    static void invalidate(Context c, String token) {
        AccountManager.get(c).invalidateAuthToken(Oauth.ACCOUNT_TYPE, token);
    }

    /** Stream aberto: o token está perto de vencer, reconecta com um novo antes do 401. */
    static boolean refreshIfNearExpiry(Context c) {
        return Oauth.nearExpiry(c);
    }

    static boolean hasAccount(Context c) {
        return Oauth.account(c) != null;
    }

    /** Sessão vencida: avisa uma vez (até a próxima sessão boa). */
    static void needLogin(Context c) {
        if (!Store.loginNeeded(c)) {
            Store.setLoginNeeded(c, true);
            Notifier.login(c);
        }
    }

    /** Sessão de volta: tira o aviso de entrar de novo. */
    static void restored(Context c) {
        if (Store.loginNeeded(c)) {
            Store.setLoginNeeded(c, false);
        }
        Notifier.cancelLogin(c);
    }
}
