package stream.redemoinho.alerts;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

/** Canais e notificações. Quatro canais: Alertas (som), Central sem sinal, Entrar de novo, Conexão (fixa). */
final class Notifier {
    static final String CH_ALERTS = "alertas";
    static final String CH_CENTRAL = "central";
    static final String CH_LOGIN = "login";
    static final String CH_CONN = "conexao";
    static final int ID_FG = 1;
    static final int ID_CENTRAL = 2;
    static final int ID_LOGIN = 3;

    private Notifier() {}

    private static NotificationManager nm(Context c) {
        return c.getSystemService(NotificationManager.class);
    }

    static void channels(Context c) {
        NotificationManager m = nm(c);
        m.createNotificationChannel(new NotificationChannel(CH_ALERTS, "Alertas",
                NotificationManager.IMPORTANCE_HIGH));
        m.createNotificationChannel(new NotificationChannel(CH_CENTRAL, "NAS sem sinal",
                NotificationManager.IMPORTANCE_HIGH));
        m.createNotificationChannel(new NotificationChannel(CH_LOGIN, "Entrar de novo",
                NotificationManager.IMPORTANCE_HIGH));
        NotificationChannel conn = new NotificationChannel(CH_CONN, "Conexão",
                NotificationManager.IMPORTANCE_MIN);
        conn.setShowBadge(false);
        m.createNotificationChannel(conn);
    }

    private static PendingIntent activity(Context c, Intent i, int requestCode) {
        return PendingIntent.getActivity(c, requestCode, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static Notification.Builder builder(Context c, String channel) {
        return new Notification.Builder(c, channel).setSmallIcon(R.drawable.ic_stat_bell);
    }

    /** Notificação fixa do serviço (canal silencioso, prioridade mínima). */
    static Notification foreground(Context c, String text) {
        PendingIntent open = activity(c, new Intent(c, MainActivity.class), 0);
        return builder(c, CH_CONN)
                .setContentTitle("Alertas")
                .setContentText(text)
                .setOngoing(true)
                .setContentIntent(open)
                .build();
    }

    static void updateForeground(Context c, String text) {
        nm(c).notify(ID_FG, foreground(c, text));
    }

    /** Um alerta. Toca abre o link (click) se houver, ou o app. Mesma chave, uma vez só (ver Store). */
    static void alert(Context c, String title, String text, String click, String key) {
        Intent i = (click != null && click.startsWith("https://"))
                ? new Intent(Intent.ACTION_VIEW, Uri.parse(click))
                : new Intent(c, MainActivity.class);
        int id = (key.hashCode() & 0x7fffffff) % 100000 + 100;
        Notification n = builder(c, CH_ALERTS)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setCategory(Notification.CATEGORY_MESSAGE)
                .setAutoCancel(true)
                .setContentIntent(activity(c, i, id))
                .build();
        nm(c).notify(id, n);
    }

    static void central(Context c, boolean down) {
        String title = down ? "NAS sem sinal" : "NAS voltou a responder";
        String text = down
                ? "Sem heartbeat há mais de 15 min, ou o NAS não responde."
                : "O heartbeat voltou a chegar.";
        Notification n = builder(c, CH_CENTRAL)
                .setContentTitle(title)
                .setContentText(text)
                .setAutoCancel(true)
                .setContentIntent(activity(c, new Intent(c, MainActivity.class), 1))
                .build();
        nm(c).notify(ID_CENTRAL, n);
    }

    static void login(Context c) {
        Notification n = builder(c, CH_LOGIN)
                .setContentTitle("Entrar de novo")
                .setContentText("O login da conta Redemoinho venceu. Toque para entrar.")
                .setAutoCancel(true)
                .setContentIntent(activity(c, new Intent(c, LoginActivity.class), 2))
                .build();
        nm(c).notify(ID_LOGIN, n);
    }

    static void cancelLogin(Context c) {
        nm(c).cancel(ID_LOGIN);
    }
}
