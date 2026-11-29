package stream.redemoinho.alerts;

import android.app.Service;
import android.content.Intent;
import android.os.IBinder;

/** Serviço que o Android liga para falar com a conta "Redemoinho" (Authenticator). */
public class AuthService extends Service {
    private Authenticator authenticator;

    @Override
    public void onCreate() {
        super.onCreate();
        authenticator = new Authenticator(this);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return authenticator.getIBinder();
    }
}
