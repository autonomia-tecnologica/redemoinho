package stream.redemoinho.alerts;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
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
        int pad = dp(Theme.SPACE_16);
        root.setPadding(pad, dp(Theme.SPACE_12), pad, dp(Theme.SPACE_16));
        scroll.addView(root);

        TextView titulo = texto("Máquinas", Theme.DISPLAY_SIZE, Theme.DISPLAY_WEIGHT, pal.text);
        root.addView(titulo);

        conta = texto("", Theme.CAPTION_SIZE, Theme.CAPTION_WEIGHT, pal.muted);
        conta.setLineSpacing(0, 1.25f);
        conta.setPadding(0, dp(Theme.SPACE_8), 0, 0);
        root.addView(conta);

        aviso = texto("", Theme.BODY_SIZE, Theme.BODY_WEIGHT, pal.bad);
        aviso.setPadding(0, dp(Theme.SPACE_16), 0, 0);
        aviso.setVisibility(View.GONE);
        root.addView(aviso);

        atualizado = texto("", Theme.CAPTION_SIZE, Theme.CAPTION_WEIGHT, pal.muted);
        atualizado.setPadding(0, dp(Theme.SPACE_16), 0, dp(Theme.SPACE_12));
        root.addView(atualizado);

        cartoes = new LinearLayout(this);
        cartoes.setOrientation(LinearLayout.VERTICAL);
        root.addView(cartoes);

        Button atualizar = botao("Atualizar", true);
        atualizar.setOnClickListener(v -> buscar());
        LinearLayout.LayoutParams lpBotao = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lpBotao.topMargin = dp(Theme.SPACE_12);
        root.addView(atualizar, lpBotao);

        Button entrar = botao("Entrar na conta Redemoinho", false);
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
        GradientDrawable fundo = redondo(pal.surface, Theme.RADIUS_CARD);
        fundo.setStroke(dp(1), pal.line);
        c.setBackground(fundo);
        int pad = dp(Theme.SPACE_16);
        c.setPadding(pad, pad, pad, pad);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(Theme.SPACE_12);
        c.setLayoutParams(lp);

        LinearLayout topo = new LinearLayout(this);
        topo.setOrientation(LinearLayout.HORIZONTAL);
        topo.setGravity(Gravity.CENTER_VERTICAL);
        TextView nome = texto(m.name, Theme.TITLE_SIZE, Theme.TITLE_WEIGHT, pal.text);
        nome.setLayoutParams(new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        topo.addView(nome);

        String estado;
        int cor;
        if (m.up()) {
            estado = "no ar";
            cor = pal.ok;
        } else if (m.paused()) {
            estado = "pausada";
            cor = pal.warn;
        } else {
            estado = "fora";
            cor = pal.bad;
        }
        topo.addView(texto("● " + estado, Theme.STATE_SIZE, Theme.STATE_WEIGHT, cor));
        c.addView(topo);

        TextView visto = texto("visto " + Machines.ago(agora, m.updatedMs),
                Theme.CAPTION_SIZE, Theme.CAPTION_WEIGHT, pal.muted);
        visto.setPadding(0, dp(Theme.SPACE_4), 0, 0);
        c.addView(visto);

        if (!m.up()) {
            TextView nota = texto(m.paused()
                    ? "Agente pausado no hub: sem números agora."
                    : "Sem resposta do agente. Os números de antes não valem.",
                    Theme.BODY_SIZE, Theme.BODY_WEIGHT, pal.muted);
            nota.setPadding(0, dp(Theme.SPACE_16), 0, 0);
            c.addView(nota);
            return c;
        }

        LinearLayout linha = new LinearLayout(this);
        linha.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lpMetrica = new LinearLayout.LayoutParams(0,
                LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lpMetrica.topMargin = dp(Theme.SPACE_16);
        linha.addView(metrica("CPU", m.cpu, Machines.CPU_WARN, Machines.CPU_BAD), lpMetrica);
        linha.addView(metrica("RAM", m.ram, Machines.RAM_WARN, Machines.RAM_BAD), lpMetrica);
        linha.addView(metrica("Disco", m.disk, Machines.DISK_WARN, Machines.DISK_BAD), lpMetrica);
        c.addView(linha);

        LinearLayout temp = new LinearLayout(this);
        temp.setOrientation(LinearLayout.HORIZONTAL);
        temp.setGravity(Gravity.CENTER_VERTICAL);
        temp.setPadding(0, dp(Theme.SPACE_16), 0, 0);
        temp.addView(rotulo("Temperatura máxima"));
        if (m.temp == null) {
            TextView sem = texto("sem sensor", Theme.CAPTION_SIZE, Theme.CAPTION_WEIGHT, pal.muted);
            sem.setPadding(dp(Theme.SPACE_8), 0, 0, 0);
            temp.addView(sem);
        } else {
            int nivel = Machines.level(m.temp, Machines.TEMP_WARN, Machines.TEMP_BAD);
            TextView valor = texto(String.format(PT, "%.0f °C", m.temp),
                    Theme.METRIC_SIZE, Theme.METRIC_WEIGHT, cor(nivel));
            valor.setPadding(dp(Theme.SPACE_8), 0, 0, 0);
            temp.addView(valor);
        }
        c.addView(temp);
        return c;
    }

    /** Uma métrica: rótulo pequeno em caixa alta, número médio colorido pelo nível, barra de 6 dp. */
    private View metrica(String rotulo, Double pct, double alerta, double ruim) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(0, 0, dp(Theme.SPACE_12), 0);
        col.addView(rotulo(rotulo));
        if (pct == null) {
            col.addView(texto("—", Theme.METRIC_SIZE, Theme.METRIC_WEIGHT, pal.muted));
            return col;
        }
        int nivel = Machines.level(pct, alerta, ruim);
        col.addView(texto(String.format(PT, "%.0f%%", pct),
                Theme.METRIC_SIZE, Theme.METRIC_WEIGHT, cor(nivel)));
        BarView barra = new BarView(this, pal.track);
        barra.set(pct, cor(nivel));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(Theme.BAR_HEIGHT));
        lp.topMargin = dp(Theme.SPACE_8);
        col.addView(barra, lp);
        return col;
    }

    private int cor(int nivel) {
        if (nivel == Machines.BAD) {
            return pal.bad;
        }
        return nivel == Machines.WARN ? pal.warn : pal.ok;
    }

    /** Botão do desenho do app: primário preenchido em blue com texto moon, secundário contornado. */
    private Button botao(String texto, boolean primario) {
        Button b = new Button(this);
        b.setText(texto);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, Theme.BUTTON_SIZE);
        b.setTypeface(Theme.typeface(Theme.BUTTON_WEIGHT));
        b.setAllCaps(false);
        b.setTextColor(primario ? pal.onPrimary : pal.accent);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dp(48));
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(Theme.SPACE_16), dp(Theme.SPACE_12), dp(Theme.SPACE_16), dp(Theme.SPACE_12));
        b.setElevation(0);
        b.setStateListAnimator(null);
        b.setBackground(fundoBotao(primario));
        b.setBackgroundTintList(null);
        return b;
    }

    private Drawable fundoBotao(boolean primario) {
        GradientDrawable forma = new GradientDrawable();
        forma.setShape(GradientDrawable.RECTANGLE);
        forma.setCornerRadius(dp(Theme.RADIUS_CONTROL));
        forma.setColor(primario ? pal.primary : pal.surface);
        forma.setStroke(dp(1), primario ? pal.primary : pal.line);

        GradientDrawable mascara = new GradientDrawable();
        mascara.setShape(GradientDrawable.RECTANGLE);
        mascara.setCornerRadius(dp(Theme.RADIUS_CONTROL));
        mascara.setColor(0xFFFFFFFF);

        int alfa = primario ? 0x33 : 0x40;
        int cor = primario ? pal.onPrimary : pal.glow;
        return new RippleDrawable(ColorStateList.valueOf(comAlfa(cor, alfa)), forma, mascara);
    }

    private static int comAlfa(int cor, int alfa) {
        return (cor & 0x00FFFFFF) | (alfa << 24);
    }

    private TextView texto(String s, int sp, int peso, int cor) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(cor);
        t.setTypeface(Theme.typeface(peso));
        t.setIncludeFontPadding(false);
        return t;
    }

    /** Rótulo de métrica: 12/600, caixa alta e tracking de 0,08 em (mesma regra do portal). */
    private TextView rotulo(String s) {
        TextView t = texto(s, Theme.LABEL_SIZE, Theme.LABEL_WEIGHT, pal.muted);
        t.setAllCaps(true);
        t.setLetterSpacing(Theme.LABEL_TRACKING);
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
