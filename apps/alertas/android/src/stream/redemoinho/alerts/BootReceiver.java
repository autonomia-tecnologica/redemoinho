package stream.redemoinho.alerts;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Depois do boot: agenda o vigia e sobe o serviço (sem sessão, o serviço pede login). */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            return;
        }
        WatchJob.schedule(c);
        AlertService.start(c);
    }
}
