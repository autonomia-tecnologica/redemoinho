package stream.redemoinho.painel;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import stream.redemoinho.luna.Luna;

/**
 * Aba web do app: Apps e OpenCode são os fronts que já existem, abertos numa WebView.
 *
 * O host da URL configurada fica dentro da WebView, junto com o host do Authelia: o login do
 * OpenCode redireciona para lá e precisa voltar sem sair para o navegador. A sessão é o cookie
 * que o CookieManager guarda; o app não vê nem guarda a senha. Qualquer outro link sai para o
 * navegador. Sem rede, a página de aviso usa o tema Luna e o texto de strings.xml.
 */
final class WebTab {

    private final Activity activity;
    private final WebView web;
    private final String url;
    private final String host;
    private final String authHost;
    private boolean loaded;
    private boolean offline;

    WebTab(Activity activity, String url, String authHost) {
        this.activity = activity;
        this.url = url;
        this.authHost = authHost;
        host = Uri.parse(url).getHost();
        web = new WebView(activity);
        web.setBackgroundColor(Luna.PALETTE.bg);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(web, true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (internal(uri)) {
                    return false;
                }
                try {
                    activity.startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (ActivityNotFoundException e) {
                    if ("redemoinho".equals(uri.getScheme())) {
                        Toast.makeText(activity, activity.getString(R.string.web_missing),
                                Toast.LENGTH_SHORT).show();
                    }
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request,
                    WebResourceError error) {
                if (request.isForMainFrame()) {
                    offline = true;
                    view.loadDataWithBaseURL(null, offlinePage(), "text/html", "utf-8", null);
                }
            }
        });
    }

    WebView view() {
        return web;
    }

    /** Host da página ou o do Authelia: o login entra e volta dentro da mesma WebView. */
    private boolean internal(Uri uri) {
        if (!"https".equals(uri.getScheme())) {
            return false;
        }
        String target = uri.getHost();
        return host.equals(target) || (authHost != null && authHost.equals(target));
    }

    /** Grava os cookies da sessão no disco; o login feito uma vez continua valendo. */
    void flush() {
        CookieManager.getInstance().flush();
    }

    void show() {
        if (!loaded) {
            loaded = true;
            web.loadUrl(url);
        }
    }

    boolean canGoBack() {
        return web.canGoBack();
    }

    void goBack() {
        web.goBack();
    }

    void save(Bundle state, String key) {
        Bundle own = new Bundle();
        web.saveState(own);
        state.putBundle(key, own);
    }

    void restore(Bundle state, String key) {
        Bundle own = state.getBundle(key);
        if (own != null) {
            web.restoreState(own);
            loaded = true;
        }
    }

    void destroy() {
        web.destroy();
    }

    private String offlinePage() {
        return "<!doctype html><html lang=\"pt-BR\"><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                + "<style>" + Luna.offlineStyle() + "</style>"
                + "<p>" + activity.getString(R.string.web_offline) + "</p>";
    }
}
