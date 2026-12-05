package stream.redemoinho.painel;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Depois do boot, agenda o vigia de alertas. Sem certificado, a rodada do vigia não faz nada. */
public class BootReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            return;
        }
        WatchJob.schedule(context);
    }
}
