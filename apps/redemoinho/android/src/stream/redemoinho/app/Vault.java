package stream.redemoinho.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import org.json.JSONObject;

/**
 * Estado do enrollment em repouso: JSON selado com AES-256-GCM do Keystore.
 *
 * O arquivo de preferências guarda só o envelope cifrado; nonce, CSR, nome do aparelho e
 * certificado emitido nunca aparecem em claro no disco do aparelho.
 */
final class Vault {

    private static final String ALIAS = "redemoinho-vault";
    private static final String KEY = "state";
    private static final byte[] AAD =
            "redemoinho-redemoinho-enroll-v1".getBytes(StandardCharsets.US_ASCII);

    private final SharedPreferences prefs;

    Vault(Context context) {
        prefs = context.getSharedPreferences("redemoinho", Context.MODE_PRIVATE);
    }

    /** Estado guardado (vazio quando nunca houve enrollment ou o envelope não abre). */
    JSONObject load() {
        String sealed = prefs.getString(KEY, null);
        if (sealed == null) {
            return new JSONObject();
        }
        try {
            byte[] plain = Envelope.open(key(), sealed, AAD);
            return new JSONObject(new String(plain, StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();  // chave do Keystore perdida: pede enrollment de novo
        }
    }

    void save(JSONObject state) {
        try {
            byte[] plain = state.toString().getBytes(StandardCharsets.UTF_8);
            prefs.edit().putString(KEY, Envelope.seal(key(), plain, AAD)).apply();
        } catch (Exception e) {
            throw new IllegalStateException("não deu para selar o estado do enrollment", e);
        }
    }

    private static SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (!store.containsAlias(ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(
                    KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    // IV é gerado por SecureRandom em Envelope.seal; o AndroidKeyStore
                    // proíbe nonce do chamador a menos que isto esteja desligado.
                    .setRandomizedEncryptionRequired(false)
                    .build());
            generator.generateKey();
        }
        return (SecretKey) store.getKey(ALIAS, null);
    }
}
