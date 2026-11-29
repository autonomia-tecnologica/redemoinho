package stream.redemoinho.alerts;

import android.accounts.AccountManager;
import android.accounts.AccountAuthenticatorResponse;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.TextView;
import android.view.Gravity;
import android.widget.Toast;
import java.io.IOException;
import org.json.JSONException;

/**
 * Entrar na central: faz o PAR no Authelia e abre o Firefox (já logado no Authelia, com 2FA). Esta tela
 * não mostra login nem guarda senha; quem termina é a CallbackActivity, na volta do Firefox.
 */
public class LoginActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        AccountAuthenticatorResponse resp = getIntent().getParcelableExtra(AccountManager.KEY_ACCOUNT_AUTHENTICATOR_RESPONSE);
        if (resp != null) {
            Oauth.pendingResponse = resp;
        }
        TextView t = new TextView(this);
        t.setText("Abrindo o Firefox para entrar na conta Redemoinho...");
        t.setTextSize(16);
        t.setGravity(Gravity.CENTER);
        Bars.fit(t);
        setContentView(t);

        new Thread(() -> {
            try {
                Oauth.Flow f = Oauth.startPar();
                Store.setOauth(this, f.state, f.verifier);
                runOnUiThread(() -> {
                    openBrowser(f.url);
                    finish();
                });
            } catch (IOException | RuntimeException e) {
                runOnUiThread(() -> {
                    Toast.makeText(this, "Sem conexão com o servidor de login. Tente de novo.", Toast.LENGTH_LONG).show();
                    finish();
                });
            }
        }, "alerts-login").start();
    }

    private void openBrowser(String url) {
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
        i.addCategory(Intent.CATEGORY_BROWSABLE);
        try {
            i.setPackage(Oauth.FIREFOX);
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            i.setPackage(null); // sem Firefox: o navegador padrão (o login é o mesmo Authelia)
            try {
                startActivity(i);
            } catch (ActivityNotFoundException e2) {
                Toast.makeText(this, "Nenhum navegador para entrar.", Toast.LENGTH_LONG).show();
            }
        }
    }
}
