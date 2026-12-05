package stream.redemoinho.painel;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;

/**
 * Notificação dos alertas novos do histórico. Somente leitura: o título e a mensagem aparecem na
 * notificação; na tela de bloqueio, a versão pública mostra só o aviso genérico.
 */
final class AlertNotifier {

    static final String CHANNEL = "alertas";

    private AlertNotifier() {}

    static void channel(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(CHANNEL,
                context.getString(R.string.alerts_channel),
                NotificationManager.IMPORTANCE_HIGH);
        channel.setDescription(context.getString(R.string.alerts_channel_hint));
        manager.createNotificationChannel(channel);
    }

    /** {@code key} é o id do alerta: a mesma notificação não se repete. */
    static void show(Context context, String key, String title, String message) {
        String heading = title.isEmpty() ? context.getString(R.string.alerts_untitled) : title;
        Notification publicVersion = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle(context.getString(R.string.alerts_public))
                .build();
        Notification notification = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle(heading)
                .setContentText(message)
                .setStyle(new Notification.BigTextStyle().bigText(message))
                .setContentIntent(open(context))
                .setAutoCancel(true)
                .setVisibility(Notification.VISIBILITY_PRIVATE)
                .setPublicVersion(publicVersion)
                .build();
        context.getSystemService(NotificationManager.class)
                .notify(key.hashCode(), notification);
    }

    private static PendingIntent open(Context context) {
        Intent intent = new Intent(context, MainActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(context, 0, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
