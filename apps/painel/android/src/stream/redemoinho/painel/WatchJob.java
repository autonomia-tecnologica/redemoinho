package stream.redemoinho.painel;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import javax.net.ssl.SSLContext;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Vigia em segundo plano: a cada 15 min, e depois do boot, lê o histórico de alertas da API com o
 * certificado do aparelho e notifica os novos.
 *
 * Exceção documentada ao gate: a notificação é somente leitura e fica dentro do mTLS, então este
 * vigia dispensa a biometria, que continua exigida para o resto do app. Só fala com a API do painel.
 */
public class WatchJob extends JobService {

    static final int JOB_ID = 1;
    static final long PERIOD_MS = 15 * 60 * 1000L;

    static void schedule(Context context) {
        JobScheduler scheduler = context.getSystemService(JobScheduler.class);
        JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(context, WatchJob.class))
                .setPeriodic(PERIOD_MS)
                .setPersisted(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .build();
        scheduler.schedule(job);
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try {
                check();
            } finally {
                jobFinished(params, false);
            }
        }, "painel-watch").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true; // o sistema interrompeu: a próxima rodada tenta de novo
    }

    /** Uma rodada: sem certificado ou sem resposta, não muda o estado; senão notifica os novos. */
    private void check() {
        Identity identity = Identity.open(this);
        if (!identity.enrolled()) {
            return;
        }
        try {
            SSLContext tls = Tls.context(identity.store(), Identity.DEVICE_ALIAS, Api.ca(this));
            Api.Reply reply = new Api(Config.API_BASE, tls).alerts(Config.ALERT_LIMIT);
            if (reply.code != 200) {
                return;
            }
            JSONArray alerts = reply.body.optJSONArray("alerts");
            if (alerts == null) {
                return;
            }
            List<String> ids = new ArrayList<>();
            Map<String, JSONObject> byId = new HashMap<>();
            for (int i = 0; i < alerts.length(); i++) {
                JSONObject alert = alerts.optJSONObject(i);
                String id = alert == null ? "" : alert.optString("id", "");
                if (!id.isEmpty()) {
                    ids.add(id);
                    byId.put(id, alert);
                }
            }
            List<String> pending = AlertWatch.pending(ids, AlertStore.seen(this),
                    AlertStore.primed(this));
            // a API devolve o mais novo primeiro; notifica do mais antigo para o mais novo
            for (int i = pending.size() - 1; i >= 0; i--) {
                JSONObject alert = byId.get(pending.get(i));
                AlertNotifier.show(this, pending.get(i),
                        alert.optString("title", ""), alert.optString("message", ""));
            }
            // notifica antes de gravar: se o processo cair no meio, o alerta volta (no máximo, repetido)
            AlertStore.save(this, new HashSet<>(ids));
        } catch (Exception e) {
            // sem rede, sem Tailscale ou certificado recusado: a próxima rodada tenta de novo
        }
    }
}
