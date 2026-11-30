package apps.launcher;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Window;
import android.view.WindowInsetsController;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

/**
 * Casca do front da página de aplicações: abre {@code Config.SERVER_URL} numa WebView. A tela,
 * a busca, a lista (de /api/apps) e o cache são do próprio front (web), o mesmo da página.
 * Links para fora do servidor abrem no navegador.
 *
 * O fundo da janela e da WebView segue o tema claro/escuro do sistema, com as mesmas cores do
 * front (claro #f3f8fb, escuro #08161f): sem piscar branco/cinza ao abrir. As barras do sistema
 * ficam na cor do fundo, com ícones escuros no claro e claros no escuro.
 */
public class MainActivity extends Activity {

    private static final int BG_LIGHT = 0xFFF3F8FB;
    private static final int BG_DARK = 0xFF08161F;

    private static final String OFFLINE_PAGE =
            "<!doctype html><html lang=\"pt-BR\"><meta charset=\"utf-8\">"
            + "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            + "<meta name=\"color-scheme\" content=\"light dark\">"
            + "<style>"
            + ":root{color-scheme:light dark;--bg:#f3f8fb;--text:#0f2230}"
            + "@media (prefers-color-scheme:dark){:root{--bg:#08161f;--text:#e6f3fa}}"
            + "html,body{margin:0;background:var(--bg);color:var(--text)}"
            + "p{font:16px system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;line-height:1.4;padding:24px}"
            + "</style>"
            + "<p>Sem conexão com a VPN. Ligue o Tailscale e volte ao app.</p>";

    private WebView web;
    private String host;
    private boolean offline;

    @Override
    @SuppressWarnings("deprecation") // setStatusBarColor/setNavigationBarColor: alvo 34, sem edge-to-edge
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        boolean dark = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        int bg = dark ? BG_DARK : BG_LIGHT;
        Window window = getWindow();
        window.setBackgroundDrawable(new ColorDrawable(bg)); // fundo antes da WebView pintar
        window.setStatusBarColor(bg);
        window.setNavigationBarColor(bg);
        host = Uri.parse(Config.SERVER_URL).getHost();

        web = new WebView(this);
        web.setBackgroundColor(bg); // sem branco entre a abertura e a página
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true); // a última lista fica no localStorage do front
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if ("https".equals(uri.getScheme()) && host.equals(uri.getHost())) {
                    return false; // o próprio front
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (ActivityNotFoundException e) {
                    // Sem app para abrir. Deep link da suíte (redemoinho://<slug> sem o APK
                    // instalado) avisa curto em vez de engolir; link externo (https sem
                    // navegador) segue silencioso, como antes.
                    if ("redemoinho".equals(uri.getScheme())) {
                        Toast.makeText(MainActivity.this, "App não instalado neste aparelho.",
                                Toast.LENGTH_SHORT).show();
                    }
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // Só a página principal: sem rede e sem o front no cache do service worker.
                if (request.isForMainFrame()) {
                    offline = true;
                    view.loadDataWithBaseURL(null, OFFLINE_PAGE, "text/html", "utf-8", null);
                }
            }
        });
        setContentView(web);

        if (Build.VERSION.SDK_INT >= 30) {
            // Depois do setContentView: antes dele o DecorView (e o controlador) ainda é nulo.
            // Ícones da barra do sistema: escuros no tema claro, claros no escuro.
            WindowInsetsController ic = window.getInsetsController();
            if (ic != null) {
                ic.setSystemBarsAppearance(
                        dark ? 0
                                : WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                                  | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
        }

        if (state == null) {
            web.loadUrl(Config.SERVER_URL + "/");
        } else {
            web.restoreState(state);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Voltou ao app depois da página de erro: tenta o front de novo.
        if (offline) {
            offline = false;
            web.loadUrl(Config.SERVER_URL + "/");
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
