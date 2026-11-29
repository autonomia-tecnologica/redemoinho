package stream.redemoinho.alerts;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.AuthenticatorException;
import android.accounts.OperationCanceledException;
import android.content.Context;
import android.os.Bundle;
import java.io.IOException;

/**
 * Sessão da central: o access token (Bearer) da conta "Redemoinho" (AccountManager.getAuthToken, que
 * renova sozinho). Sem conta ou com o refresh recusado, a sessão está vencida: avisa "Entrar de novo".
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
