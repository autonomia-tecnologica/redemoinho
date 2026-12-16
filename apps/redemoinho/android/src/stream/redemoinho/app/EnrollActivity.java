package stream.redemoinho.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;
import stream.redemoinho.luna.Luna;

/**
 * Enrollment do aparelho: gera a chave no Keystore, mostra o CSR e espera a aprovação.
 *
 * O pedido vai em {@code POST /api/enroll} (sem certificado; o nonce é a capacidade) e a resposta
 * de {@code GET /api/enroll/<nonce>} traz o certificado quando o admin aprova. O estado fica selado
 * no {@link Vault}; o certificado instalado vai para o Keystore, junto da chave do aparelho.
 */
public class EnrollActivity extends Activity {

    private static final long POLL_MS = 10_000L;

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler handler = new Handler(Looper.getMainLooper());

    private Identity identity;
    private Vault vault;
    private Api api;

    private TextView status;
    private TextView nonceView;
    private TextView csrView;
    private TextView copy;
    private TextView check;
    private TextView generate;

    private boolean busy;
    private String pendingNonce;
    private final Runnable pollTick = this::poll;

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
        View root = layout();
        Ui.fitSystemBars(root);
        setContentView(root);
        restore();
    }

    private View layout() {
        Luna.Palette pal = Luna.PALETTE;
        LinearLayout column = Ui.column(this);
        int pad = Ui.dp(this, Luna.SPACE_20);
        column.setPadding(pad, pad, pad, pad);
        column.setBackgroundColor(pal.bg);

        column.addView(Ui.display(this, getString(R.string.enroll_title), pal.text));
        column.addView(Ui.body(this, getString(R.string.enroll_body), pal.muted),
                Ui.block(this, Luna.SPACE_12));
        column.addView(Ui.caption(this,
                getString(R.string.enroll_device, Enroll.deviceName()), pal.muted),
                Ui.block(this, Luna.SPACE_8));

        status = Ui.state(this, "", pal.text);
        column.addView(status, Ui.block(this, Luna.SPACE_16));

        generate = Ui.button(this, getString(R.string.enroll_generate), view -> generate());
        column.addView(generate, Ui.block(this, Luna.SPACE_12));

        nonceView = Ui.caption(this, "", pal.muted);
        nonceView.setTextIsSelectable(true);
        column.addView(nonceView, Ui.block(this, Luna.SPACE_12));

        column.addView(Ui.label(this, getString(R.string.enroll_csr_title), pal.muted),
                Ui.block(this, Luna.SPACE_12));
        csrView = Ui.caption(this, "", pal.text);
        csrView.setTypeface(Typeface.MONOSPACE);  // CSR é código: mono no conteúdo, papel caption
        csrView.setTextIsSelectable(true);
        csrView.setBackground(Ui.box(this, pal.surface, pal.line, Luna.RADIUS_CONTROL));
        int inner = Ui.dp(this, Luna.SPACE_8);
        csrView.setPadding(inner, inner, inner, inner);
        csrView.setVisibility(View.GONE);
        column.addView(csrView, Ui.block(this, Luna.SPACE_8));

        copy = Ui.buttonSecondary(this, getString(R.string.enroll_copy), view -> copyCsr());
        copy.setVisibility(View.GONE);
        column.addView(copy, Ui.block(this, Luna.SPACE_8));
        check = Ui.buttonSecondary(this, getString(R.string.enroll_check), view -> poll());
        check.setVisibility(View.GONE);
        column.addView(check, Ui.block(this, Luna.SPACE_8));

        TextView back = Ui.buttonSecondary(this, getString(R.string.enroll_back),
                view -> finish());
        back.setGravity(Gravity.CENTER);
        column.addView(back, Ui.block(this, Luna.SPACE_16));

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(pal.bg);
        scroll.addView(column, new ScrollView.LayoutParams(Ui.MATCH, Ui.WRAP));
        return scroll;
    }

    private void restore() {
        JSONObject saved = vault.load();
        String nonce = saved.optString("nonce", "");
        String csr = saved.optString("csr", "");
        if (identity.enrolled()) {
            status.setText(getString(R.string.enroll_approved));
            return;
        }
        if (!nonce.isEmpty() && !csr.isEmpty()) {
            pendingNonce = nonce;
            showPending(csr, nonce);
            schedulePoll();
        }
    }

    private void generate() {
        if (busy) {
            return;
        }
        busy = true;
        generate.setEnabled(false);
        status.setText(getString(R.string.enroll_working));
        worker.execute(() -> {
            try {
                String csr = Enroll.csrPem(identity);
                String device = Enroll.deviceName();
                String nonce = request(csr, device);
                JSONObject saved = vault.load();
                saved.put("nonce", nonce);
                saved.put("csr", csr);
                saved.put("device", device);
                saved.put("state", "pending");
                saved.remove("certificate");
                vault.save(saved);
                runOnUiThread(() -> {
                    busy = false;
                    generate.setEnabled(true);
                    pendingNonce = nonce;
                    showPending(csr, nonce);
                    status.setText(getString(R.string.enroll_pending));
                    schedulePoll();
                });
            } catch (Exception e) {
                Log.e("Redemoinho", "enrollment: falha ao falar com " + Config.API_BASE, e);
                try {
                    JSONObject saved = vault.load();
                    saved.put("state", "error");
                    vault.save(saved);
                } catch (Exception ignored) {
                    // sem o estado selado, a tela ainda mostra o erro
                }
                runOnUiThread(() -> {
                    busy = false;
                    generate.setEnabled(true);
                    status.setText(getString(R.string.enroll_error));
                });
            }
        });
    }

    /** POST /api/enroll; 409 é nonce repetido e merece um nonce novo, uma vez. */
    private String request(String csr, String device) throws Exception {
        String nonce = Enroll.nonce();
        Api.Reply reply = api().enroll(Enroll.body(csr, nonce, device));
        if (reply.code == 409) {
            nonce = Enroll.nonce();
            reply = api().enroll(Enroll.body(csr, nonce, device));
        }
        if (reply.code != 201) {
            throw new Api.Error("/api/enroll", reply.code);
        }
        return nonce;
    }

    private void poll() {
        if (busy || pendingNonce == null) {
            return;
        }
        busy = true;
        status.setText(getString(R.string.enroll_working));
        final String nonce = pendingNonce;
        worker.execute(() -> {
            try {
                Api.Reply reply = api().enrollment(nonce);
                if (reply.code == 404) {
                    runOnUiThread(() -> {
                        busy = false;
                        pendingNonce = null;
                        status.setText(getString(R.string.enroll_expired));
                    });
                    return;
                }
                if (reply.code != 200) {
                    throw new Api.Error("/api/enroll", reply.code);
                }
                String state = reply.body.optString("state", "pending");
                String certificate = reply.body.optString("certificate", "");
                if ("approved".equals(state) && !certificate.isEmpty()) {
                    identity.install(certificate);
                    JSONObject saved = vault.load();
                    saved.put("nonce", nonce);
                    saved.put("state", "approved");
                    saved.put("certificate", certificate);
                    vault.save(saved);
                    runOnUiThread(this::approved);
                } else if ("denied".equals(state)) {
                    runOnUiThread(() -> {
                        busy = false;
                        pendingNonce = null;
                        status.setText(getString(R.string.enroll_denied));
                        check.setVisibility(View.GONE);
                    });
                } else {
                    runOnUiThread(() -> {
                        busy = false;
                        status.setText(getString(R.string.enroll_pending));
                        schedulePoll();
                    });
                }
            } catch (Exception e) {
                Log.e("Redemoinho", "enrollment: consulta falhou em " + Config.API_BASE, e);
                runOnUiThread(() -> {
                    busy = false;
                    status.setText(getString(R.string.enroll_error));
                    schedulePoll();
                });
            }
        });
    }

    private void approved() {
        busy = false;
        pendingNonce = null;
        handler.removeCallbacks(pollTick);
        status.setText(getString(R.string.enroll_approved));
        csrView.setVisibility(View.GONE);
        copy.setVisibility(View.GONE);
        check.setVisibility(View.GONE);
        setResult(RESULT_OK);
        finish();
    }

    private void showPending(String csr, String nonce) {
        csrView.setText(csr);
        csrView.setVisibility(View.VISIBLE);
        nonceView.setText(getString(R.string.enroll_nonce, nonce));
        copy.setVisibility(View.VISIBLE);
        check.setVisibility(View.VISIBLE);
    }

    private void copyCsr() {
        ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        clipboard.setPrimaryClip(ClipData.newPlainText("csr", csrView.getText()));
        status.setText(getString(R.string.enroll_copied));
    }

    private void schedulePoll() {
        handler.removeCallbacks(pollTick);
        handler.postDelayed(pollTick, POLL_MS);
    }

    private synchronized Api api() throws Exception {
        if (api == null) {
            api = new Api(Config.API_BASE, Tls.context(null, null, null));
        }
        return api;
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(pollTick);
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (pendingNonce != null) {
            schedulePoll();
        }
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        super.onDestroy();
    }
}
