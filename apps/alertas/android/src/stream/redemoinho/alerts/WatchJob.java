package stream.redemoinho.alerts;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/**
 * Vigia do heartbeat, independente do serviço (JobScheduler, a cada 15 min). Sem heartbeat há mais de
 * 15 min, ou o ntfy sem resposta: "NAS sem sinal" uma vez; quando volta, "NAS voltou a responder".
 */
public class WatchJob extends JobService {
    static final int JOB_ID = 137;
    static final long STALE_S = 15 * 60L;

    static void schedule(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(c, WatchJob.class))
                .setPeriodic(15 * 60 * 1000L)
                .setPersisted(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .build();
        js.schedule(job);
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try {
                check();
            } finally {
                jobFinished(params, false);
            }
        }, "alerts-watch").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true; // o sistema interrompeu: roda de novo no próximo ciclo
    }

    private void check() {
        boolean up = false;
        try {
            String token = Session.token(this);
            if (token == null) {
                Session.needLogin(this);
                return;
            }
            long nowS = System.currentTimeMillis() / 1000L;
            String url = Config.NAS_URL + "/" + Config.HEARTBEAT_TOPIC + "/json?poll=1&since=1h";
            HttpURLConnection c = Feed.get(url, token, false);
            int code = c.getResponseCode();
            if (Feed.needsLogin(c, code)) {
                Session.needLogin(this);
                c.disconnect();
                return;
            }
            if (code == 200) {
                long last = 0;
                try (BufferedReader r = new BufferedReader(
                        new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = r.readLine()) != null) {
                        if (line.isEmpty()) {
                            continue;
                        }
                        JSONObject m = new JSONObject(line);
                        if ("message".equals(m.optString("event"))) {
                            last = Math.max(last, m.optLong("time", 0L));
                        }
                    }
                }
                if (last > 0) {
                    Store.setHeartbeat(this, last * 1000L);
                }
                up = last > 0 && nowS - last <= STALE_S;
            }
        } catch (Exception e) {
            up = false; // sem resposta do ntfy ou do Authelia (sem Tailscale, sem rede, caído)
        }
        Session.restored(this);
        boolean wasDown = Store.isDown(this);
        if (!up && !wasDown) {
            Store.setDown(this, true);
            Notifier.central(this, true);
        } else if (up && wasDown) {
            Store.setDown(this, false);
            Notifier.central(this, false);
        }
    }
}
