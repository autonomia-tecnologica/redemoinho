package stream.redemoinho.alerts;

import android.accounts.AbstractAccountAuthenticator;
import android.accounts.Account;
import android.accounts.AccountAuthenticatorResponse;
import android.accounts.AccountManager;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import java.io.IOException;

/**
 * Autenticador da conta "Redemoinho" (Configurações > Contas). Não guarda senha: o access token vem de
 * Oauth.accessToken (cache + refresh). Sem refresh válido, devolve a tela de entrar (LoginActivity).
 */
final class Authenticator extends AbstractAccountAuthenticator {
    private final Context ctx;

    Authenticator(Context c) {
        super(c);
        this.ctx = c;
    }

    @Override
    public Bundle addAccount(AccountAuthenticatorResponse response, String accountType,
                             String authTokenType, String[] requiredFeatures, Bundle options) {
        Oauth.pendingResponse = response;
        return loginIntent();
    }

    @Override
    public Bundle getAuthToken(AccountAuthenticatorResponse response, Account account,
                               String authTokenType, Bundle options) {
        if (!Oauth.TOKEN_TYPE.equals(authTokenType)) {
            return error(AccountManager.ERROR_CODE_UNSUPPORTED_OPERATION, "tipo de token desconhecido");
        }
        String token;
        try {
            token = Oauth.accessToken(ctx, account);
        } catch (IOException e) {
            return error(AccountManager.ERROR_CODE_NETWORK_ERROR, "sem resposta do Authelia");
        }
        if (token == null) {
            return loginIntent();
        }
        Bundle b = new Bundle();
        b.putString(AccountManager.KEY_ACCOUNT_NAME, account.name);
        b.putString(AccountManager.KEY_ACCOUNT_TYPE, account.type);
        b.putString(AccountManager.KEY_AUTHTOKEN, token);
        return b;
    }

    @Override
    public String getAuthTokenLabel(String authTokenType) {
        return "Acesso ao NAS";
    }

    @Override
    public Bundle updateCredentials(AccountAuthenticatorResponse response, Account account,
                                    String authTokenType, Bundle options) {
        Oauth.pendingResponse = response;
        return loginIntent();
    }

    @Override
    public Bundle confirmCredentials(AccountAuthenticatorResponse response, Account account, Bundle options) {
        return null;
    }

    @Override
    public Bundle editProperties(AccountAuthenticatorResponse response, String accountType) {
        return null;
    }

    @Override
    public Bundle hasFeatures(AccountAuthenticatorResponse response, Account account, String[] features) {
        Bundle b = new Bundle();
        b.putBoolean(AccountManager.KEY_BOOLEAN_RESULT, false);
        return b;
    }

    private Bundle loginIntent() {
        Intent i = new Intent(ctx, LoginActivity.class);
        i.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Bundle b = new Bundle();
        b.putParcelable(AccountManager.KEY_INTENT, i);
        return b;
    }

    private static Bundle error(int code, String msg) {
        Bundle b = new Bundle();
        b.putInt(AccountManager.KEY_ERROR_CODE, code);
        b.putString(AccountManager.KEY_ERROR_MESSAGE, msg);
        return b;
    }
}
