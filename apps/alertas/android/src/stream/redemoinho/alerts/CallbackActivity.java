package stream.redemoinho.alerts;

import android.app.Activity;
import android.net.Uri;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;

/**
 * Volta do Firefox (stream.redemoinho.alerts:/oauth2redirect?code=...&state=...). Confere o state, troca
 * o código pelo token (com o verificador PKCE), grava a conta e sobe o serviço e o vigia.
 */
public class CallbackActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Theme.Palette pal = Theme.of(this);
        TextView t = new TextView(this);
        t.setText("Entrando na conta Redemoinho...");
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, Theme.BODY_SIZE);
        t.setTextColor(pal.text);
        t.setTypeface(Theme.typeface(Theme.BODY_WEIGHT));
        t.setBackgroundColor(pal.bg);
        t.setPadding(Theme.dp(this, Theme.SPACE_24), Theme.dp(this, Theme.SPACE_24),
                Theme.dp(this, Theme.SPACE_24), Theme.dp(this, Theme.SPACE_24));
        t.setGravity(Gravity.CENTER);
        Bars.fit(t);
        setContentView(t);

        Uri uri = getIntent().getData();
        String code = uri == null ? null : uri.getQueryParameter("code");
        String st = uri == null ? null : uri.getQueryParameter("state");
        String[] pending = Store.takeOauth(this);
        if (uri == null || uri.getQueryParameter("error") != null || code == null
                || pending == null || st == null || !pending[0].equals(st)) {
            falha("Não consegui entrar. Toque em Entrar e tente de novo.");
            return;
        }
        new Thread(() -> {
            try {
                Oauth.complete(this, code, pending[1]);
                Session.restored(this);
                AlertService.start(this);
                WatchJob.schedule(this);
                Oauth.answerPending(Oauth.account(this));
                runOnUiThread(() -> {
                    Toast.makeText(this, "Conta Redemoinho pronta.", Toast.LENGTH_SHORT).show();
                    finish();
                });
            } catch (IOException | RuntimeException e) {
                runOnUiThread(() -> falha("Não deu para concluir a entrada. Tente de novo."));
            }
        }, "alerts-callback").start();
    }

    private void falha(String msg) {
        runOnUiThread(() -> {
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show();
            finish();
        });
    }
}
