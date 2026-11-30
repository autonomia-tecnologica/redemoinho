package stream.redemoinho.alerts;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsetsController;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Tela de estado: uma linha por máquina (NAS, desktop, VPS) com o que o hub do Beszel mede, e o estado da
 * conta e do heartbeat em letra pequena. Atualiza ao abrir e a cada 30 s com a tela aberta. Sobe o serviço e o vigia.
 */
public class MainActivity extends Activity {
    private static final long REFRESH_MS = 30_000;
    private static final Locale PT = Locale.forLanguageTag("pt-BR");

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            buscar();
            handler.postDelayed(this, REFRESH_MS);
        }
    };

    private Theme.Palette pal;
    private float dp;
    private TextView conta;
    private TextView aviso;
    private TextView atualizado;
    private LinearLayout cartoes;
    private Resultado ultimo;
    private boolean ocupado;

    /** Resultado de uma leitura: máquinas (se deu) ou o motivo de não ter dado. */
    private static final class Resultado {
        final List<Machines.Machine> maquinas;
        final String erro;
        final long quando;

        Resultado(List<Machines.Machine> maquinas, String erro, long quando) {
            this.maquinas = maquinas;
            this.erro = erro;
            this.quando = quando;
        }
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Notifier.channels(this);
        dp = getResources().getDisplayMetrics().density;
        pal = Theme.of(this);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(pal.bg);
        Bars.fit(scroll);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, dp(12), pad, pad);
        scroll.addView(root);

        TextView titulo = texto("Máquinas", 28, true, pal.text);
        root.addView(titulo);

        conta = texto("", 13, false, pal.muted);
        conta.setPadding(0, dp(6), 0, 0);
        root.addView(conta);

        aviso = texto("", 14, false, pal.bad);
        aviso.setPadding(0, dp(14), 0, 0);
        aviso.setVisibility(View.GONE);
        root.addView(aviso);

        atualizado = texto("", 13, false, pal.muted);
        atualizado.setPadding(0, dp(14), 0, dp(10));
        root.addView(atualizado);

        cartoes = new LinearLayout(this);
        cartoes.setOrientation(LinearLayout.VERTICAL);
        root.addView(cartoes);

        Button atualizar = new Button(this);
        atualizar.setText("Atualizar");
        atualizar.setOnClickListener(v -> buscar());
        LinearLayout.LayoutParams lpBotao = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpBotao.topMargin = dp(8);
        root.addView(atualizar, lpBotao);

        Button entrar = new Button(this);
        entrar.setText("Entrar na conta Redemoinho");
        entrar.setOnClickListener(v -> startActivity(new Intent(this, LoginActivity.class)));
        root.addView(entrar, lpBotao);

        setContentView(scroll);

        if (Build.VERSION.SDK_INT >= 30) {
            // Depois do setContentView: antes dele o DecorView (e o controlador) ainda é nulo.
            // Ícones da barra do sistema: escuros no tema claro, claros no escuro.
            WindowInsetsController ic = getWindow().getInsetsController();
            if (ic != null) {
                ic.setSystemBarsAppearance(
                        Theme.isDark(this) ? 0
                                : WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                                  | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
        }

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
        mostraConta();
        handler.removeCallbacks(tick);
        handler.post(tick);
    }

    @Override
    protected void onPause() {
        handler.removeCallbacks(tick);
        super.onPause();
    }

    /** Lê o hub em segundo plano (rede nunca no fio principal) e mostra o resultado. Um pedido de cada vez. */
    private void buscar() {
        if (ocupado) {
            return;
        }
        ocupado = true;
        new Thread(() -> {
            Resultado r = carrega();
            runOnUiThread(() -> {
                ocupado = false;
                if (r.maquinas != null) {
                    ultimo = r;
                }
                mostraMaquinas(r);
                mostraConta();
            });
        }).start();
    }

    private Resultado carrega() {
        try {
            HttpURLConnection con = Session.open(this,
                    Config.METRICS_URL + "/api/collections/systems/records?perPage=50", false);
            if (con == null) {
                return new Resultado(null, "Sessão vencida. Toque em Entrar na conta Redemoinho.", now());
            }
            String corpo;
            try (InputStream in = con.getInputStream()) {
                corpo = ler(in);
            } finally {
                con.disconnect();
            }
            return new Resultado(Machines.parse(corpo, Config.MACHINE_ORDER), null, now());
        } catch (IllegalArgumentException e) {
            return new Resultado(null, "O hub mandou uma resposta fora do formato.", now());
        } catch (IOException e) {
            String motivo = e.getMessage() == null ? "" : e.getMessage();
            if (motivo.contains("negou")) {
                return new Resultado(null, "O NAS recusou a sessão. Em Configurações > Contas > Redemoinho, "
                        + "apague a conta e entre de novo.", now());
            }
            return new Resultado(null, "Sem resposta do hub (NAS ou Tailscale). Tente de novo.", now());
        }
    }

    private void mostraMaquinas(Resultado r) {
        if (r.erro != null) {
            aviso.setText(ultimo == null ? r.erro
                    : r.erro + " Mostrando os números de " + hora(ultimo.quando) + ".");
            aviso.setVisibility(View.VISIBLE);
        } else {
            aviso.setVisibility(View.GONE);
        }
        atualizado.setText(r.maquinas != null
                ? "Atualizado às " + hora(r.quando) + " · a cada 30 s com a tela aberta"
                : "Última tentativa às " + hora(r.quando));

        cartoes.removeAllViews();
        Resultado mostra = ultimo;
        if (mostra == null) {
            return;
        }
        for (Machines.Machine m : mostra.maquinas) {
            cartoes.addView(cartao(m, now()));
        }
    }

    /** Conta, sessão e heartbeat, em letra pequena (o que já existia na tela). */
    private void mostraConta() {
        boolean tem = Session.hasAccount(this);
        boolean logado = tem && !Store.loginNeeded(this);
        long hb = Store.heartbeat(this);
        String ultimoHb = hb == 0 ? "nenhum ainda" : hora(hb);
        conta.setText("Conta Redemoinho: " + (tem ? "ok" : "não criada")
                + " · Sessão: " + (logado ? "ok" : "entrar de novo")
                + "\nÚltimo heartbeat: " + ultimoHb
                + " · NAS: " + (Store.isDown(this) ? "SEM SINAL" : "ok"));
    }

    private View cartao(Machines.Machine m, long agora) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(redondo(pal.card, 16));
        int pad = dp(18);
        c.setPadding(pad, pad, pad, pad);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(14);
        c.setLayoutParams(lp);

        LinearLayout topo = new LinearLayout(this);
        topo.setOrientation(LinearLayout.HORIZONTAL);
        topo.setGravity(Gravity.CENTER_VERTICAL);
        TextView nome = texto(m.name, 20, true, pal.text);
        nome.setLayoutParams(new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        topo.addView(nome);

        String rotulo;
        int cor;
        if (m.up()) {
            rotulo = "no ar";
            cor = pal.ok;
        } else if (m.paused()) {
            rotulo = "pausada";
            cor = pal.warn;
        } else {
            rotulo = "fora";
            cor = pal.bad;
        }
        topo.addView(texto("● " + rotulo, 16, true, cor));
        c.addView(topo);

        TextView visto = texto("visto " + Machines.ago(agora, m.updatedMs), 13, false, pal.muted);
        visto.setPadding(0, dp(2), 0, 0);
        c.addView(visto);

        if (!m.up()) {
            TextView nota = texto(m.paused()
                    ? "Agente pausado no hub: sem números agora."
                    : "Sem resposta do agente. Os números de antes não valem.", 15, false, pal.muted);
            nota.setPadding(0, dp(14), 0, 0);
            c.addView(nota);
            return c;
        }

        LinearLayout linha = new LinearLayout(this);
        linha.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lpMetrica = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lpMetrica.topMargin = dp(16);
        linha.addView(metrica("CPU", m.cpu, Machines.CPU_WARN, Machines.CPU_BAD), lpMetrica);
        linha.addView(metrica("RAM", m.ram, Machines.RAM_WARN, Machines.RAM_BAD), lpMetrica);
        linha.addView(metrica("Disco", m.disk, Machines.DISK_WARN, Machines.DISK_BAD), lpMetrica);
        c.addView(linha);

        LinearLayout temp = new LinearLayout(this);
        temp.setOrientation(LinearLayout.HORIZONTAL);
        temp.setGravity(Gravity.CENTER_VERTICAL);
        temp.setPadding(0, dp(16), 0, 0);
        temp.addView(texto("Temperatura máxima", 14, false, pal.muted));
        if (m.temp == null) {
            temp.addView(texto("  sem sensor", 14, false, pal.muted));
        } else {
            int nivel = Machines.level(m.temp, Machines.TEMP_WARN, Machines.TEMP_BAD);
            temp.addView(texto("  " + String.format(PT, "%.0f °C", m.temp), 18, true, cor(nivel)));
        }
        c.addView(temp);
        return c;
    }

    /** Uma métrica: rótulo pequeno, número grande colorido pelo nível, barra arredondada embaixo. */
    private View metrica(String rotulo, Double pct, double alerta, double ruim) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(0, 0, dp(12), 0);
        col.addView(texto(rotulo, 13, false, pal.muted));
        if (pct == null) {
            col.addView(texto("—", 26, true, pal.muted));
            return col;
        }
        int nivel = Machines.level(pct, alerta, ruim);
        col.addView(texto(String.format(PT, "%.0f%%", pct), 26, true, cor(nivel)));
        BarView barra = new BarView(this, pal.track);
        barra.set(pct, cor(nivel));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(8));
        lp.topMargin = dp(8);
        col.addView(barra, lp);
        return col;
    }

    private int cor(int nivel) {
        if (nivel == Machines.BAD) {
            return pal.bad;
        }
        return nivel == Machines.WARN ? pal.warn : pal.ok;
    }

    private TextView texto(String s, int sp, boolean negrito, int cor) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(cor);
        if (negrito) {
            t.setTypeface(Typeface.DEFAULT_BOLD);
        }
        return t;
    }

    private GradientDrawable redondo(int cor, int raioDp) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.RECTANGLE);
        g.setCornerRadius(dp(raioDp));
        g.setColor(cor);
        return g;
    }

    private int dp(int v) {
        return (int) (v * dp);
    }

    private static long now() {
        return System.currentTimeMillis();
    }

    private static String hora(long quando) {
        return new SimpleDateFormat("HH:mm", PT).format(new Date(quando));
    }

    private static String ler(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
