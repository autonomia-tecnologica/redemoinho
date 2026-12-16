package stream.redemoinho.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.security.cert.X509Certificate;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.SSLException;
import org.json.JSONException;
import org.json.JSONObject;
import stream.redemoinho.luna.Luna;

/**
 * APK único da suíte: Início, Alertas e Apps.
 *
 * <p>A entrada é uma máquina de estados ({@link EntryState}) derivada do certificado, da biometria e
 * do pedido de enrollment. Sem certificado, a tela explica a inscrição e não abre
 * {@link android.hardware.biometrics.BiometricPrompt}; a aba Apps pode abrir, porque o portal não
 * usa o certificado do aparelho. Depois do certificado, o app explica a biometria, pede o cadastro
 * quando falta e só então marca o app como pronto. Nas entradas seguintes, o gate biométrico abre
 * o app. A exceção do vigia de alertas continua em {@link WatchJob}.
 */
public class MainActivity extends Activity {

    private static final int TAB_HOME = 0;
    private static final int TAB_ALERTS = 1;
    private static final int TAB_APPS = 2;
    private static final int[] TAB_LABELS = {
        R.string.tab_home, R.string.tab_alerts, R.string.tab_apps,
    };
    private static final String STATE_TAB = "tab";
    private static final long EXPIRING_MS = 7L * 24 * 60 * 60 * 1000;

    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    private Identity identity;
    private Vault vault;
    private FrameLayout content;
    private View lock;
    private TextView lockBody;
    private TextView lockExpiry;
    private TextView lockRenew;
    private View entry;
    private LinearLayout entryBox;
    private TextView[] tabs;
    private HomeTab home;
    private AlertsTab alertas;
    private WebTab appsTab;

    private static final String POST_NOTIFICATIONS = "android.permission.POST_NOTIFICATIONS";
    private static final int REQUEST_NOTIFICATIONS = 1;

    private Api api;
    private int current = TAB_HOME;
    private EntryState.State entryState;
    private boolean unlocked;
    private boolean prompting;
    private boolean statusBusy;
    private boolean netmapBusy;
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
        vault = new Vault(this);
        AlertNotifier.channel(this);
        WatchJob.schedule(this);  // idempotente: o mesmo id substitui o agendamento
        if (state != null) {
            current = state.getInt(STATE_TAB, TAB_HOME);
        }

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(pal.bg);
        root.addView(shell(), new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
        root.addView(buildEntry(), new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
        root.addView(buildLock(), new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
        Ui.fitSystemBars(root);
        setContentView(root);

        if (state != null) {
            if (state.getBundle("web") != null) {
                apps().restore(state, "web");
            }
        }
        applyEntryState(false);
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
        int barH = Ui.dp(this, Luna.SPACE_8);
        int barV = Ui.dp(this, Luna.SPACE_4);
        bar.setPadding(barH, barV, barH, barV);
        tabs = new TextView[TAB_LABELS.length];
        int gap = Ui.dp(this, Luna.SPACE_4);
        for (int i = 0; i < TAB_LABELS.length; i++) {
            TextView tab = Ui.state(this, getString(TAB_LABELS[i]), pal.muted);
            tab.setGravity(Gravity.CENTER);
            int horizontal = Ui.dp(this, Luna.SPACE_12);
            int vertical = Ui.dp(this, Luna.SPACE_8);
            tab.setPadding(horizontal, vertical, horizontal, vertical);
            tab.setMinHeight(Ui.dp(this, Luna.TOUCH_MIN));
            tab.setClickable(true);
            tab.setFocusable(true);
            final int index = i;
            tab.setOnClickListener(view -> selectTab(index));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, Ui.WRAP, 1f);
            params.setMargins(gap, 0, gap, 0);
            bar.addView(tab, params);
            tabs[i] = tab;
        }
        paintTabs(current);
        shell.addView(bar, new LinearLayout.LayoutParams(Ui.MATCH, Ui.WRAP));

        home = new HomeTab(this, this::openEnroll);
        home.onRefresh(view -> {
            loadStatus(identity.enrolled());
            loadNetmap();
        });
        alertas = new AlertsTab(this);
        return shell;
    }

    private View buildEntry() {
        Luna.Palette pal = Luna.PALETTE;
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(pal.bg);
        entryBox = Ui.column(this);
        entryBox.setGravity(Gravity.CENTER);
        int pad = Ui.dp(this, Luna.SPACE_24);
        entryBox.setPadding(pad, pad, pad, pad);
        overlay.addView(entryBox, new FrameLayout.LayoutParams(Ui.MATCH, Ui.WRAP, Gravity.CENTER));
        entry = overlay;
        return overlay;
    }

    private View buildLock() {
        Luna.Palette pal = Luna.PALETTE;
        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(pal.bg);
        LinearLayout box = Ui.column(this);
        box.setGravity(Gravity.CENTER);
        int pad = Ui.dp(this, Luna.SPACE_24);
        box.setPadding(pad, pad, pad, pad);
        box.addView(Ui.heading(this, getString(R.string.locked_title), pal.text));
        TextView why = Ui.body(this, getString(R.string.locked_why), pal.muted);
        why.setGravity(Gravity.CENTER);
        box.addView(why, Ui.block(this, Luna.SPACE_8));
        lockBody = Ui.caption(this, getString(R.string.locked_body), pal.muted);
        lockBody.setGravity(Gravity.CENTER);
        box.addView(lockBody, Ui.block(this, Luna.SPACE_12));
        lockExpiry = Ui.state(this, "", pal.warn);
        lockExpiry.setGravity(Gravity.CENTER);
        lockExpiry.setVisibility(View.GONE);
        box.addView(lockExpiry, Ui.block(this, Luna.SPACE_8));
        lockRenew = Ui.buttonSecondary(this, getString(R.string.entry_renew),
                view -> openEnroll());
        lockRenew.setVisibility(View.GONE);
        box.addView(lockRenew, Ui.block(this, Luna.SPACE_12));
        TextView button = Ui.button(this, getString(R.string.gate_unlock), view -> unlock());
        box.addView(button, Ui.block(this, Luna.SPACE_24));
        overlay.addView(box, new FrameLayout.LayoutParams(Ui.MATCH, Ui.WRAP, Gravity.CENTER));
        lock = overlay;
        return overlay;
    }

    /** Lê o estado da entrada; o texto de cada estado fica em strings.xml. */
    private EntryState.Facts entryFacts() {
        EntryState.Facts facts = new EntryState.Facts();
        facts.enrolled = identity.enrolled();
        X509Certificate[] chain = identity.chain();
        if (chain != null && chain.length > 0) {
            long notAfter = chain[0].getNotAfter().getTime();
            long now = System.currentTimeMillis();
            facts.expired = notAfter <= now;
            facts.expiring = !facts.expired && notAfter <= now + EXPIRING_MS;
        }
        int auth = Gate.status(this);
        facts.biometricHardware = auth != Gate.NO_HARDWARE && auth != Gate.HW_UNAVAILABLE;
        facts.biometricEnrolled = auth == Gate.OK;
        JSONObject saved = vault.load();
        facts.ready = saved.optBoolean("gate_ready", false);
        facts.requestPending = !saved.optString("nonce", "").isEmpty()
                && !saved.optString("csr", "").isEmpty();
        facts.requestError = "error".equals(saved.optString("state", ""));
        facts.revoked = saved.optBoolean("revoked", false);
        return facts;
    }

    private int expiryDays() {
        X509Certificate[] chain = identity.chain();
        if (chain == null || chain.length == 0) {
            return 0;
        }
        long remaining = chain[0].getNotAfter().getTime() - System.currentTimeMillis();
        return (int) Math.max(0, (remaining + 86_399_999L) / 86_400_000L);
    }

    private void applyEntryState(boolean justActivated) {
        EntryState.State state = EntryState.state(entryFacts());
        entryState = state;

        if (justActivated) {
            unlocked = true;
            hideLock();
            showEntry(EntryState.State.READY, null, true);
            return;
        }
        if (EntryState.gate(state)) {
            hideEntry();
            if (unlocked) {
                hideLock();
                selectTab(current);
            } else {
                showLock(state);
                unlock();
            }
            return;
        }
        hideLock();
        showEntry(state, null, false);
    }

    private void maybeApplyEntry() {
        if (EntryState.state(entryFacts()) == entryState) {
            return;
        }
        applyEntryState(false);
    }

    private void showLock(EntryState.State state) {
        Luna.Palette pal = Luna.PALETTE;
        lock.setVisibility(View.VISIBLE);
        lockBody.setText(getString(R.string.locked_body));
        lockBody.setTextColor(pal.muted);
        boolean expiring = state == EntryState.State.EXPIRING;
        lockExpiry.setVisibility(expiring ? View.VISIBLE : View.GONE);
        if (expiring) {
            lockExpiry.setText(getString(R.string.entry_expiring_lock, expiryDays()));
        }
        lockRenew.setVisibility(expiring ? View.VISIBLE : View.GONE);
    }

    private void showEntry(EntryState.State state, String note, boolean afterActivation) {
        Luna.Palette pal = Luna.PALETTE;
        entryBox.removeAllViews();
        int title;
        int body;
        int label = 0;
        Runnable action = null;
        switch (state) {
            case NO_CERTIFICATE:
                title = R.string.entry_no_cert_title;
                body = R.string.entry_no_cert_body;
                label = R.string.entry_enroll;
                action = this::openEnroll;
                break;
            case PENDING:
                title = R.string.entry_pending_title;
                body = R.string.entry_pending_body;
                label = R.string.entry_pending_action;
                action = this::openEnroll;
                break;
            case REQUESTING:
                title = R.string.entry_requesting_title;
                body = R.string.entry_requesting_body;
                break;
            case REQUEST_ERROR:
                title = R.string.entry_request_error_title;
                body = R.string.entry_request_error_body;
                label = R.string.entry_retry;
                action = this::openEnroll;
                break;
            case REVOKED:
                title = R.string.entry_revoked_title;
                body = R.string.entry_revoked_body;
                label = R.string.entry_reenroll;
                action = this::reenroll;
                break;
            case EXPIRED:
                title = R.string.entry_expired_title;
                body = R.string.entry_expired_body;
                label = R.string.entry_renew;
                action = this::openEnroll;
                break;
            case EXPIRING:
                title = R.string.entry_expiring_title;
                body = R.string.entry_expiring_body;
                label = R.string.entry_renew;
                action = this::openEnroll;
                break;
            case APPROVED_NEEDS_BIOMETRIC:
                title = R.string.entry_approved_title;
                body = R.string.entry_approved_body;
                label = R.string.entry_activate;
                action = this::activate;
                break;
            case READY:
                title = R.string.entry_ready_title;
                body = R.string.entry_ready_body;
                label = R.string.entry_open;
                action = this::openApp;
                maybeAskNotifications(afterActivation);
                break;
            case NO_BIOMETRIC:
                title = R.string.entry_no_biometric_title;
                body = R.string.entry_no_biometric_body;
                label = R.string.entry_settings;
                action = this::openSettings;
                break;
            case NO_HARDWARE:
                title = R.string.entry_no_hardware_title;
                body = R.string.entry_no_hardware_body;
                label = R.string.entry_alerts_only;
                action = this::finish;
                askNotifications();
                break;
            default:
                title = R.string.entry_checking_title;
                body = R.string.entry_checking_body;
                break;
        }

        TextView heading = Ui.display(this, getString(title), pal.text);
        heading.setGravity(Gravity.CENTER);
        entryBox.addView(heading);
        TextView support = Ui.body(this,
                state == EntryState.State.EXPIRING ? getString(body, expiryDays())
                        : getString(body),
                pal.muted);
        support.setGravity(Gravity.CENTER);
        entryBox.addView(support, Ui.block(this, Luna.SPACE_12));
        if (note != null) {
            TextView error = Ui.state(this, note, pal.bad);
            error.setGravity(Gravity.CENTER);
            entryBox.addView(error, Ui.block(this, Luna.SPACE_12));
        }
        if (action != null) {
            final Runnable chosen = action;
            entryBox.addView(Ui.button(this, getString(label), view -> chosen.run()),
                    Ui.block(this, Luna.SPACE_24));
        }
        if (EntryState.apps(state)) {
            entryBox.addView(Ui.buttonSecondary(this, getString(R.string.entry_apps),
                    view -> openApps()), Ui.block(this, Luna.SPACE_12));
        }
        entry.setVisibility(View.VISIBLE);
    }

    /** A permissão de notificação sai depois do enrollment e da biometria, não na abertura. */
    private void maybeAskNotifications(boolean afterActivation) {
        if (afterActivation) {
            askNotifications();
        }
    }

    private void hideEntry() {
        entry.setVisibility(View.GONE);
    }

    private void hideLock() {
        lock.setVisibility(View.GONE);
    }

    /** Gate da abertura: a tela de bloqueio já explica por que a biometria é pedida. */
    private void unlock() {
        askGate(R.string.gate_title, R.string.gate_subtitle, new Gate.Callback() {
            @Override
            public void unlocked() {
                unlocked = true;
                hideLock();
                selectTab(current);
            }

            @Override
            public void failed(String reason) {
                lockBody.setText(reason);
                lockBody.setTextColor(Luna.PALETTE.bad);
                EntryState.State state = EntryState.state(entryFacts());
                if (!EntryState.gate(state)) {
                    entryState = null;
                    applyEntryState(false);
                }
            }
        });
    }

    /** Etapa que explica a biometria e cria a chave do gate; só aqui o app vira pronto. */
    private void activate() {
        askGate(R.string.gate_enroll_title, R.string.gate_enroll_subtitle, new Gate.Callback() {
            @Override
            public void unlocked() {
                try {
                    JSONObject saved = vault.load();
                    saved.put("gate_ready", true);
                    saved.put("revoked", false);
                    vault.save(saved);
                } catch (Exception ignored) {
                    // sem o estado selado, o próximo onResume pede a biometria outra vez
                }
                unlocked = true;
                entryState = EntryState.State.READY;
                applyEntryState(true);
            }

            @Override
            public void failed(String reason) {
                showEntry(EntryState.State.APPROVED_NEEDS_BIOMETRIC, reason, false);
            }
        });
    }

    private void askGate(int title, int subtitle, Gate.Callback callback) {
        if (prompting) {
            return;
        }
        prompting = true;
        Gate.unlock(this, identity, title, subtitle, new Gate.Callback() {
            @Override
            public void unlocked() {
                prompting = false;
                callback.unlocked();
            }

            @Override
            public void failed(String reason) {
                prompting = false;
                callback.failed(reason);
            }
        });
    }

    private void openEnroll() {
        startActivity(new Intent(this, EnrollActivity.class));
    }

    private void reenroll() {
        identity.reset();
        entryState = null;
        openEnroll();
    }

    private void openApps() {
        hideEntry();
        selectTab(TAB_APPS);
    }

    private void openApp() {
        hideEntry();
        unlocked = true;
        hideLock();
        selectTab(current);
    }

    private void openSettings() {
        try {
            Intent intent = new Intent(Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                    ? Settings.ACTION_BIOMETRIC_ENROLL : Settings.ACTION_SECURITY_SETTINGS);
            startActivity(intent);
        } catch (ActivityNotFoundException e) {
            try {
                startActivity(new Intent(Settings.ACTION_SECURITY_SETTINGS));
            } catch (ActivityNotFoundException ignored) {
                showEntry(EntryState.State.NO_BIOMETRIC,
                        getString(R.string.entry_no_settings), false);
            }
        }
    }

    /** A aba selecionada ganha pílula e acento; a inativa fica só com o texto de apoio. */
    private void paintTabs(int index) {
        Luna.Palette pal = Luna.PALETTE;
        for (int i = 0; i < tabs.length; i++) {
            boolean selected = i == index;
            tabs[i].setTextColor(selected ? pal.accent : pal.muted);
            tabs[i].setBackground(selected ? Ui.pill(this, pal.active) : null);
        }
    }

    private void selectTab(int index) {
        if (index < 0 || index >= TAB_LABELS.length) {
            return;
        }
        if (!unlocked && !(entryState != null && EntryState.apps(entryState))) {
            return;
        }
        current = index;
        paintTabs(index);
        content.removeAllViews();
        View view;
        if (index == TAB_HOME) {
            if (identity.enrolled()) {
                home.enrolled();
                if (identity.needsEnrollment()) {
                    home.offerEnrollment();
                }
                loadStatus(true);
                loadNetmap();
            } else {
                home.enrolling();
            }
            view = scroll(home.view());
        } else if (index == TAB_ALERTS) {
            if (identity.enrolled()) {
                view = scroll(alertas.view());
                loadAlerts();
            } else {
                alertas.needsCert(this::openEnroll);
                view = scroll(alertas.view());
            }
        } else {
            WebTab tab = apps();
            view = tab.view();
            tab.show();
        }
        content.addView(view, new FrameLayout.LayoutParams(Ui.MATCH, Ui.MATCH));
    }

    private View scroll(View inner) {
        // A view da aba é reaproveitada entre trocas: sai do ScrollView anterior
        // antes de entrar no novo, senão o addView recusa o pai antigo.
        if (inner.getParent() instanceof ViewGroup) {
            ((ViewGroup) inner.getParent()).removeView(inner);
        }
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Luna.PALETTE.bg);
        scroll.setFillViewport(true);
        scroll.addView(inner, new ScrollView.LayoutParams(Ui.MATCH, Ui.WRAP));
        return scroll;
    }

    private WebTab apps() {
        if (appsTab == null) {
            appsTab = new WebTab(this, Config.APPS_URL);
        }
        return appsTab;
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
                    Tls.context(identity.store(), Identity.DEVICE_ALIAS, null));
        }
        return api;
    }

    private void markRevoked() {
        try {
            JSONObject saved = vault.load();
            if (!saved.optBoolean("revoked", false)) {
                saved.put("revoked", true);
                vault.save(saved);
            }
        } catch (Exception ignored) {
            // o 401 ainda aparece na tela; o estado selado é só para a próxima abertura
        }
    }

    private void clearRevoked() {
        try {
            JSONObject saved = vault.load();
            if (saved.optBoolean("revoked", false)) {
                saved.put("revoked", false);
                vault.save(saved);
            }
        } catch (Exception ignored) {
            // sem o selo, a próxima abertura lê o certificado e decide de novo
        }
    }

    private boolean revokedBy(Exception error) {
        return error instanceof Api.Error && ((Api.Error) error).code == 401
                && identity.enrolled();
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
                clearRevoked();
                runOnUiThread(() -> {
                    statusBusy = false;
                    home.show(reply.body);
                });
            } catch (Exception e) {
                Log.e("Redemoinho", "status: falha em " + Config.API_BASE, e);
                if (revokedBy(e)) {
                    markRevoked();
                }
                runOnUiThread(() -> {
                    statusBusy = false;
                    home.fail(message(e));
                    if (revokedBy(e)) {
                        unlocked = false;
                        entryState = null;
                        applyEntryState(false);
                    }
                });
            }
        });
    }

    private void loadNetmap() {
        if (!identity.enrolled() || netmapBusy) {
            return;
        }
        netmapBusy = true;
        home.mapLoading();
        worker.execute(() -> {
            try {
                Api.Reply reply = api().netmap();
                if (reply.code != 200) {
                    throw new Api.Error("/api/netmap", reply.code);
                }
                clearRevoked();
                runOnUiThread(() -> {
                    netmapBusy = false;
                    home.showMap(reply.body);
                });
            } catch (Exception e) {
                Log.e("Redemoinho", "netmap: falha em " + Config.API_BASE, e);
                if (revokedBy(e)) {
                    markRevoked();
                }
                runOnUiThread(() -> {
                    netmapBusy = false;
                    home.mapFail(message(e));
                    if (revokedBy(e)) {
                        unlocked = false;
                        entryState = null;
                        applyEntryState(false);
                    }
                });
            }
        });
    }

    private void loadAlerts() {
        if (alertsBusy) {            return;
        }
        if (!identity.enrolled()) {
            alertas.needsCert(this::openEnroll);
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
                clearRevoked();
                runOnUiThread(() -> {
                    alertsBusy = false;
                    alertas.show(reply.body);
                });
            } catch (Exception e) {
                Log.e("Redemoinho", "alerts: falha em " + Config.API_BASE, e);
                if (revokedBy(e)) {
                    markRevoked();
                }
                runOnUiThread(() -> {
                    alertsBusy = false;
                    alertas.fail(message(e), MainActivity.this::loadAlerts);
                    if (revokedBy(e)) {
                        unlocked = false;
                        entryState = null;
                        applyEntryState(false);
                    }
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
        if (prompting) {
            return;
        }
        if (unlocked) {
            if (EntryState.gate(EntryState.state(entryFacts()))) {
                selectTab(current);
                return;
            }
            unlocked = false;
        }
        maybeApplyEntry();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putInt(STATE_TAB, current);
        if (appsTab != null) {
            appsTab.save(out, "web");
        }
    }

    @Override
    public void onBackPressed() {
        if (current == TAB_APPS && appsTab != null && appsTab.canGoBack()) {
            appsTab.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        worker.shutdownNow();
        if (appsTab != null) {
            appsTab.destroy();
        }
        super.onDestroy();
    }
}
