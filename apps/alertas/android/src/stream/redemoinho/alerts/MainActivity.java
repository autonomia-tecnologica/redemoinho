package stream.redemoinho.alerts;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.text.DateFormat;
import java.util.Date;

/** Tela de estado: sessão, último heartbeat e se a central está sem sinal. Sobe o serviço e o vigia. */
public class MainActivity extends Activity {
    private TextView status;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Notifier.channels(this);
        float dp = getResources().getDisplayMetrics().density;
        int pad = (int) (20 * dp);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setPadding(pad, pad, pad, pad);
        Bars.fit(root);

        TextView title = new TextView(this);
        title.setText("Alertas");
        title.setTextSize(22);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        root.addView(title);

        status = new TextView(this);
        status.setTextSize(16);
        status.setPadding(0, pad, 0, pad);
        root.addView(status);

        Button entrar = new Button(this);
        entrar.setText("Entrar na conta Redemoinho");
        entrar.setOnClickListener(v -> startActivity(new Intent(this, LoginActivity.class)));
        root.addView(entrar);

        Button atualizar = new Button(this);
        atualizar.setText("Atualizar");
        atualizar.setOnClickListener(v -> refresh());
        root.addView(atualizar);

        setContentView(root);

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        WatchJob.schedule(this);
        AlertService.start(this);
        if (!Session.hasAccount(this)) {
            startActivity(new Intent(this, LoginActivity.class));
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        refresh();
    }

    private void refresh() {
        boolean conta = Session.hasAccount(this);
        boolean logged = conta && !Store.loginNeeded(this);
        long hb = Store.heartbeat(this);
        String ultimo = hb == 0 ? "nenhuma ainda"
                : DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(new Date(hb));
        String central = Store.isDown(this) ? "SEM SINAL" : "ok";
        status.setText("Conta Redemoinho: " + (conta ? "ok" : "não criada")
                + "\nSessão: " + (logged ? "ok" : "entrar de novo")
                + "\nÚltimo heartbeat: " + ultimo
                + "\nNAS: " + central);
    }
}
