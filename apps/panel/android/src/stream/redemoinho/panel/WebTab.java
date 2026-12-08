package stream.redemoinho.panel;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import stream.redemoinho.luna.Luna;

/**
 * Aba web do app: o portal da casa, aberto numa WebView presa ao host configurado.
 *
 * Qualquer link para outro host sai para o navegador. Sem rede, a página de aviso usa o tema Luna
 * e o texto de strings.xml.
 */
final class WebTab {

    private final Activity activity;
    private final WebView web;
    private final String url;
    private final String host;
    private boolean loaded;
    private boolean offline;

    WebTab(Activity activity, String url) {
        this.activity = activity;
        this.url = url;
        host = Uri.parse(url).getHost();
        web = new WebView(activity);
        web.setBackgroundColor(Luna.PALETTE.bg);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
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

    /** Só o host da página fica dentro da WebView; link externo sai para o navegador. */
    private boolean internal(Uri uri) {
        if (!"https".equals(uri.getScheme())) {
            return false;
        }
        return host.equals(uri.getHost());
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
                + "<h1 style=\"" + Ui.displayCss()
                + ";margin:0;padding:" + Luna.SPACE_32 + "px " + Luna.SPACE_24 + "px 0\">"
                + activity.getString(R.string.web_offline_title) + "</h1>"
                + "<p>" + activity.getString(R.string.web_offline) + "</p>";
    }
}
