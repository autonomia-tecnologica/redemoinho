package stream.redemoinho.painel;

import android.app.Activity;
import android.content.pm.PackageManager;
import android.content.Intent;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.SSLException;
import org.json.JSONException;
import stream.redemoinho.luna.Luna;

/**
 * APK único da suíte: Início, Alertas, Apps e OpenCode, atrás de um gate biométrico.
 *
 * O app só fala com a API do painel ({@link Api}); as abas Apps e OpenCode abrem os fronts próprios
 * numa WebView, cada uma no host configurado. Nada de rede no fio principal: as leituras rodam
 * num executor e voltam com runOnUiThread.
 */
public class MainActivity extends Activity {

    private static final int TAB_HOME = 0;
    private static final int TAB_ALERTS = 1;
    private static final int TAB_APPS = 2;
    private static final int TAB_OPENCODE = 3;
    private static final int[] TAB_LABELS = {
        R.string.tab_home, R.string.tab_alerts, R.string.tab_apps, R.string.tab_opencode,
    };
    private static final String STATE_TAB = "tab";

    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    private Identity identity;
    private FrameLayout content;
    private View lock;
    private TextView lockBody;
    private TextView[] tabs;
    private HomeTab home;
    private AlertsTab alertas;
    private WebTab[] webTabs = new WebTab[2];

    private static final String POST_NOTIFICATIONS = "android.permission.POST_NOTIFICATIONS";
    private static final int REQUEST_NOTIFICATIONS = 1;

    private Api api;
    private int current = TAB_HOME;
    private boolean unlocked;
    private boolean prompting;
    private boolean statusBusy;
    private boolean alertsBusy;

    @Override
    @SuppressWarnings("deprecation")  // barras do sistema: alvo 35, sem edge-to-edge
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Luna.Palette pal = Luna.PALETTE;
        Window window = getWindow();
        window.setBackgroundDrawable(new ColorDrawable(pal.bg));
        window.setStatusBarColor(pal.systemBar);
        window.setNavigationBarColor(pal.systemBar);

        identity = Identity.open(this);
        AlertNotifier.channel(this);
        WatchJob.schedule(this);  // idempotente: o mesmo id substitui o agendamento
        askNotifications();
        if (state != null) {
            current = state.getInt(STATE_TAB, TAB_HOME);
        }

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(pal.bg);
        root.addView(shell(), new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
        root.addView(buildLock(), new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
        Ui.fitSystemBars(root);
        setContentView(root);

        if (state != null) {
            for (int i = 0; i < webTabs.length; i++) {
                if (state.getBundle("web" + i) != null) {
                    web(i + TAB_APPS);
                    webTabs[i].restore(state, "web" + i);
                }
            }
        }
        askBiometrics();
    }

    private View shell() {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout shell = Ui.column(this);
        shell.setBackgroundColor(pal.bg);

        content = new FrameLayout(this);
        shell.addView(content, new LinearLayout.LayoutParams(Ui.MATCH, 0, 1f));

        View divider = new View(this);
        divider.setBackgroundColor(pal.line);
        shell.addView(divider, new LinearLayout.LayoutParams(Ui.MATCH, Ui.dp(this, Luna.BORDER)));

        LinearLayout bar = Ui.row(this);
        bar.setBackgroundColor(pal.surface);
        bar.setGravity(Gravity.CENTER);
        tabs = new TextView[TAB_LABELS.length];
        for (int i = 0; i < TAB_LABELS.length; i++) {
            TextView tab = Ui.text(this, getString(TAB_LABELS[i]),
                    Luna.LABEL_SIZE, Luna.LABEL_WEIGHT, pal.muted);
            tab.setGravity(Gravity.CENTER);
            tab.setLetterSpacing(Luna.LABEL_TRACKING);
            int pad = Ui.dp(this, Luna.SPACE_12);
            tab.setPadding(pad, pad, pad, pad);
            tab.setMinHeight(Ui.dp(this, Luna.TOUCH_MIN));
            tab.setClickable(true);
            tab.setFocusable(true);
            final int index = i;
            tab.setOnClickListener(view -> selectTab(index));
            bar.addView(tab, new LinearLayout.LayoutParams(0, Ui.WRAP, 1f));
            tabs[i] = tab;
        }
        shell.addView(bar, new LinearLayout.LayoutParams(Ui.MATCH, Ui.WRAP));

        home = new HomeTab(this, this::openEnroll);
        home.onRefresh(view -> loadStatus(identity.enrolled()));
        alertas = new AlertsTab(this);
        return shell;
    }

    private View buildLock() {
        Luna.Palette pal = Luna.PALETTE;
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(pal.bg);
        LinearLayout box = Ui.column(this);
        box.setGravity(Gravity.CENTER);
        int pad = Ui.dp(this, Luna.SPACE_24);
        box.setPadding(pad, pad, pad, pad);
        box.addView(Ui.text(this, getString(R.string.locked_title),
                Luna.HEADING_SIZE, Luna.HEADING_WEIGHT, pal.text));
        lockBody = Ui.text(this, getString(R.string.locked_body),
                Luna.BODY_SIZE, Luna.BODY_WEIGHT, pal.muted);
        lockBody.setGravity(Gravity.CENTER);
        box.addView(lockBody, Ui.block(this, Luna.SPACE_8));
        TextView button = Ui.button(this, getString(R.string.gate_unlock), view -> askBiometrics());
        box.addView(button, Ui.block(this, Luna.SPACE_16));
        overlay.addView(box, new FrameLayout.LayoutParams(Ui.MATCH, Ui.WRAP, Gravity.CENTER));
        lock = overlay;
        return overlay;
    }

    private void askBiometrics() {
        if (prompting) {
            return;
        }
        prompting = true;
        lockBody.setText(getString(R.string.locked_body));
        Gate.unlock(this, identity, new Gate.Callback() {
            @Override
            public void unlocked() {
                prompting = false;
                unlocked = true;
                lock.setVisibility(View.GONE);
                selectTab(current);
            }

            @Override
            public void failed(String reason) {
                prompting = false;
                lockBody.setText(reason);
            }
        });
    }

    private void openEnroll() {
        startActivity(new Intent(this, EnrollActivity.class));
    }

    private void selectTab(int index) {
        if (index < 0 || index >= TAB_LABELS.length) {
            return;
        }
        current = index;
        Luna.Palette pal = Luna.PALETTE;
        for (int i = 0; i < tabs.length; i++) {
            tabs[i].setTextColor(i == index ? pal.accent : pal.muted);
        }
        if (!unlocked) {
            return;
        }
        content.removeAllViews();
        View view;
        if (index == TAB_HOME) {
            if (identity.enrolled()) {
                home.enrolled();
                if (identity.needsEnrollment()) {
                    home.offerEnrollment();
                }
                loadStatus(true);
            } else {
                home.enrolling();
            }
            view = scroll(home.view());
        } else if (index == TAB_ALERTS) {
            view = scroll(alertas.view());
            loadAlerts();
        } else {
            WebTab tab = web(index);
            view = tab.view();
            tab.show();
        }
        content.addView(view, new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
    }

    private View scroll(View inner) {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Luna.PALETTE.bg);
        scroll.setFillViewport(true);
        scroll.addView(inner, new ScrollView.LayoutParams(Ui.MATCH, Ui.WRAP));
        return scroll;
    }

    private WebTab web(int index) {
        int slot = index - TAB_APPS;
        if (webTabs[slot] == null) {
            webTabs[slot] = new WebTab(this, slot == 0 ? Config.APPS_URL : Config.OPENCODE_URL,
                    Config.AUTH_HOST);
        }
        return webTabs[slot];
    }

    /** Android 13 em diante: a notificação do vigia só aparece com a permissão. */
    private void askNotifications() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {POST_NOTIFICATIONS}, REQUEST_NOTIFICATIONS);
        }
    }

    private synchronized Api api() throws Exception {
        if (api == null) {
            api = new Api(Config.API_BASE,
                    Tls.context(identity.store(), Identity.DEVICE_ALIAS, Api.ca(this)));
        }
        return api;
    }

    private void loadStatus(boolean enrolled) {
        if (!enrolled || statusBusy) {
            return;
        }
        statusBusy = true;
        home.enrolled();
        home.loading();
        worker.execute(() -> {
            try {
                Api.Reply reply = api().status();
                if (reply.code != 200) {
                    throw new Api.Error("/api/status", reply.code);
                }
                runOnUiThread(() -> {
                    statusBusy = false;
                    home.show(reply.body);
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    statusBusy = false;
                    home.fail(message(e));
                });
            }
        });
    }

    private void loadAlerts() {
        if (alertsBusy) {
            return;
        }
        if (!identity.enrolled()) {
            alertas.fail(getString(R.string.home_enroll_body));
            return;
        }
        alertsBusy = true;
        alertas.loading();
        worker.execute(() -> {
            try {
                Api.Reply reply = api().alerts(Config.ALERT_LIMIT);
                if (reply.code != 200) {
                    throw new Api.Error("/api/alerts", reply.code);
                }
                runOnUiThread(() -> {
                    alertsBusy = false;
                    alertas.show(reply.body);
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    alertsBusy = false;
                    alertas.fail(message(e));
                });
            }
        });
    }

    private String message(Exception e) {
        if (e instanceof Api.Error) {
            return getString(R.string.error_http, ((Api.Error) e).code);
        }
        if (e instanceof JSONException) {
            return getString(R.string.error_format);
        }
        if (e instanceof SSLException) {
            return getString(R.string.error_tls);
        }
        return getString(R.string.error_offline);
    }

    @Override
    protected void onResume() {
        super.onResume();
        api = null;  // o enrollment pode ter mudado o certificado; o contexto é refeito
        if (unlocked && !isFinishing()) {
            selectTab(current);
        }
    }

    @Override
    protected void onPause() {
        for (WebTab tab : webTabs) {
            if (tab != null) {
                tab.flush();  // a sessão do Authelia sobrevive ao app fechar
            }
        }
        super.onPause();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt(STATE_TAB, current);
        for (int i = 0; i < webTabs.length; i++) {
            if (webTabs[i] != null) {
                webTabs[i].save(out, "web" + i);
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (current >= TAB_APPS && webTabs[current - TAB_APPS] != null
                && webTabs[current - TAB_APPS].canGoBack()) {
            webTabs[current - TAB_APPS].goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        worker.shutdownNow();
        for (WebTab tab : webTabs) {
            if (tab != null) {
                tab.destroy();
            }
        }
        super.onDestroy();
    }
}
