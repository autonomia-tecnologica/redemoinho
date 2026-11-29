package stream.redemoinho.alerts;

import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/**
 * Serviço em primeiro plano: mantém os streams abertos (ntfy da casa com a sessão do Authelia, e o
 * tópico de fora no ntfy.sh). Reconecta com espera. Sem Firebase: o aparelho fala direto com o ntfy.
 */
public class AlertService extends Service {
    private static final long BACKOFF_MIN_MS = 5000L;
    private static final long BACKOFF_MAX_MS = 60000L;
    /** Sem conta ou com o refresh recusado: confere de novo só de vez em quando (não bate no Authelia). */
    private static final long AUTH_RETRY_MS = 5 * 60000L;
    /** Acorda as esperas quando o app manda a sessão de volta (depois de entrar). */
    private static final Object WAKE = new Object();

    private static volatile boolean running;
    private static volatile boolean nasUp;

    static void start(Context c) {
        try {
            c.startForegroundService(new Intent(c, AlertService.class));
        } catch (Exception ignored) {
            // o sistema recusou (app em segundo plano): o próximo passo do app sobe o serviço
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        Notifier.channels(this);
        startInForeground(nasUp ? "Escutando o NAS" : "Conectando ao NAS");
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!running) {
            running = true;
            startInForeground(nasUp ? "Escutando o NAS" : "Conectando ao NAS");
            new Thread(() -> streamLoop(Config.NAS_URL + "/" + Config.NAS_TOPICS + "/json", true),
                    "alerts-nas").start();
            if (!Config.PUBLIC_TOPIC.isEmpty()) {
                new Thread(() -> streamLoop(Config.PUBLIC_URL + "/" + Config.PUBLIC_TOPIC + "/json", false),
                        "alerts-public").start();
            }
        }
        synchronized (WAKE) {
            WAKE.notifyAll();
        }
        WatchJob.schedule(this);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        nasUp = false;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void startInForeground(String text) {
        Notifier.channels(this);
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(Notifier.ID_FG, Notifier.foreground(this, text),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(Notifier.ID_FG, Notifier.foreground(this, text));
        }
    }

    /** Um stream: lê linha a linha (JSON do ntfy) até cair; então espera e tenta de novo. */
    private void streamLoop(String url, boolean nas) {
        long backoff = BACKOFF_MIN_MS;
        while (running) {
            boolean needLogin = false;
            boolean refresh = false; // sessão perto do fim: reconecta já, com um token novo
            try {
                if (nas) {
                    // IOException: sem resposta do Authelia ou o NAS segue negando; espera e tenta
                    HttpURLConnection c = Session.open(this, url, true);
                    if (c == null) {
                        needLogin = true; // o Authelia recusou o refresh
                    } else {
                        nasUp = true;
                        Session.restored(this);
                        Notifier.updateForeground(this, "Escutando o NAS");
                        backoff = BACKOFF_MIN_MS;
                        refresh = read(c, true);
                    }
                } else {
                    HttpURLConnection c = Feed.get(url, null, true);
                    int code = c.getResponseCode();
                    if (code != 200) {
                        throw new java.io.IOException("http " + code);
                    }
                    backoff = BACKOFF_MIN_MS;
                    read(c, false);
                }
            } catch (Exception e) {
                // sem rede, sem Tailscale ou ntfy caído: a espera abaixo cuida
            }
            if (nas) {
                nasUp = false;
            }
            if (!running) {
                break;
            }
            if (refresh) {
                continue; // sem espera: o próximo Session.open já pega o token renovado
            }
            long wait = backoff;
            if (nas && needLogin) {
                Session.needLogin(this);
                Notifier.updateForeground(this, "Entrar de novo na conta Redemoinho");
                wait = AUTH_RETRY_MS;
            } else if (nas) {
                Notifier.updateForeground(this, "Sem conexão com o NAS");
            }
            try {
                synchronized (WAKE) {
                    WAKE.wait(wait);
                }
            } catch (InterruptedException ie) {
                break;
            }
            if (!needLogin) {
                backoff = Math.min(backoff * 2, BACKOFF_MAX_MS);
            }
        }
    }

    /**
     * Lê o stream linha a linha até cair. No stream do NAS, para antes de a sessão vencer (true: renovar).
     */
    private boolean read(HttpURLConnection c, boolean nas) throws java.io.IOException {
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8))) {
            String line;
            while (running && (line = r.readLine()) != null) {
                handle(line);
                if (nas && Session.refreshIfNearExpiry(this)) {
                    return true;
                }
            }
        }
        return false;
    }

    private void handle(String line) {
        if (line.isEmpty()) {
            return;
        }
        try {
            JSONObject m = new JSONObject(line);
            if (!"message".equals(m.optString("event"))) {
                return; // open, keepalive, poll_request
            }
            long now = System.currentTimeMillis();
            if (Config.HEARTBEAT_TOPIC.equals(m.optString("topic"))) {
                Store.setHeartbeat(this, now); // o heartbeat nunca vira notificação
                return;
            }
            String title = m.optString("title", "");
            if (title.isEmpty()) {
                title = "Alerta";
            }
            String text = m.optString("message", "");
            String seq = m.optString("sequence_id", "");
            String key = seq.isEmpty() ? ("t\u0001" + title + "\u0001" + text) : ("s\u0001" + seq);
            if (!Store.firstSeen(this, key, now)) {
                return;
            }
            String click = m.optString("click", "");
            Notifier.alert(this, title, text, click.isEmpty() ? null : click, key);
        } catch (Exception ignored) {
            // linha que não é JSON de mensagem: ignora
        }
    }
}
