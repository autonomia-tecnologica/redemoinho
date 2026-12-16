package stream.redemoinho.app;

import android.app.Activity;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import java.nio.charset.StandardCharsets;
import java.security.Signature;

/**
 * Gate biométrico do app: assina um desafio fixo com a chave {@code redemoinho-gate}.
 *
 * A chave exige autorização por operação; o BiometricPrompt recebe a Signature no CryptoObject e,
 * só depois da biometria confirmada, a assinatura é concluída. Sem esse passo a interface não
 * mostra dado da API. Exceção documentada: o vigia de alertas (WatchJob) lê só o histórico e
 * notifica, dentro do mTLS, sem biometria (ver docs/apps/redemoinho.md).
 */
final class Gate {

    interface Callback {
        void unlocked();

        void failed(String reason);
    }

    static final int OK = BiometricManager.BIOMETRIC_SUCCESS;
    static final int NO_HARDWARE = BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE;
    static final int HW_UNAVAILABLE = BiometricManager.BIOMETRIC_ERROR_HW_UNAVAILABLE;

    private static final byte[] CHALLENGE =
            "redemoinho-unlock-v1".getBytes(StandardCharsets.US_ASCII);

    private Gate() {}

    static void unlock(Activity activity, Identity identity, Callback callback) {
        unlock(activity, identity, R.string.gate_title, R.string.gate_subtitle, callback);
    }

    /** Mesmo gate, com título próprio para a etapa que explica e cria a chave de desbloqueio. */
    static void unlock(Activity activity, Identity identity, int title, int subtitle,
            Callback callback) {
        if (!available(activity)) {
            callback.failed(activity.getString(R.string.gate_unavailable));
            return;
        }
        final Signature signature;
        try {
            signature = identity.gateSignature();
        } catch (Exception e) {
            callback.failed(activity.getString(R.string.gate_failed));
            return;
        }
        BiometricPrompt.Builder builder = new BiometricPrompt.Builder(activity)
                .setTitle(activity.getString(title))
                .setSubtitle(activity.getString(subtitle))
                .setNegativeButton(activity.getString(R.string.gate_cancel),
                        activity.getMainExecutor(),
                        (dialog, which) -> callback.failed(
                                activity.getString(R.string.gate_cancelled)));
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            builder.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG);
        }
        builder.build().authenticate(
                new BiometricPrompt.CryptoObject(signature),
                new CancellationSignal(),
                activity.getMainExecutor(),
                new BiometricPrompt.AuthenticationCallback() {
                    @Override
                    public void onAuthenticationSucceeded(
                            BiometricPrompt.AuthenticationResult result) {
                        try {
                            Signature signed = result.getCryptoObject().getSignature();
                            signed.update(CHALLENGE);
                            signed.sign();
                            callback.unlocked();
                        } catch (Exception e) {
                            callback.failed(activity.getString(R.string.gate_failed));
                        }
                    }

                    @Override
                    public void onAuthenticationError(int code, CharSequence message) {
                        boolean cancelled = code == BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED
                                || code == BiometricPrompt.BIOMETRIC_ERROR_CANCELED;
                        callback.failed(activity.getString(cancelled
                                ? R.string.gate_cancelled : R.string.gate_failed));
                    }
                });
    }

    /** Resultado de canAuthenticate sem abrir prompt; a entrada usa para escolher o estado. */
    static int status(Activity activity) {
        BiometricManager manager = activity.getSystemService(BiometricManager.class);
        if (manager == null) {
            return OK;  // sem a checagem, o próprio prompt devolve o erro
        }
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                ? manager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG)
                : manager.canAuthenticate();
    }

    private static boolean available(Activity activity) {
        return status(activity) == OK;
    }
}
