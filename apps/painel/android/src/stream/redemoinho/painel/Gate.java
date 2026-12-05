package stream.redemoinho.painel;

import android.app.Activity;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import java.nio.charset.StandardCharsets;
import java.security.Signature;

/**
 * Gate biométrico do app: assina um desafio fixo com a chave {@code painel-gate}.
 *
 * A chave exige autorização por operação; o BiometricPrompt recebe a Signature no CryptoObject e,
 * só depois da biometria confirmada, a assinatura é concluída. Sem esse passo a interface não
 * mostra dado da API. Exceção documentada: o vigia de alertas (WatchJob) lê só o histórico e
 * notifica, dentro do mTLS, sem biometria (ver docs/apps/painel.md).
 */
final class Gate {

    interface Callback {
        void unlocked();

        void failed(String reason);
    }

    private static final byte[] CHALLENGE =
            "painel-unlock-v1".getBytes(StandardCharsets.US_ASCII);

    private Gate() {}

    static void unlock(Activity activity, Identity identity, Callback callback) {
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
                .setTitle(activity.getString(R.string.gate_title))
                .setSubtitle(activity.getString(R.string.gate_subtitle))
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

    private static boolean available(Activity activity) {
        BiometricManager manager = activity.getSystemService(BiometricManager.class);
        if (manager == null) {
            return true;  // sem a checagem, o próprio prompt devolve o erro
        }
        int result = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                ? manager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG)
                : manager.canAuthenticate();
        return result == BiometricManager.BIOMETRIC_SUCCESS;
    }
}
