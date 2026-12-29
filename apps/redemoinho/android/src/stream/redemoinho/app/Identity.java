package stream.redemoinho.app;

import android.content.Context;
import android.os.Build;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyPermanentlyInvalidatedException;
import android.security.keystore.KeyProperties;
import java.io.ByteArrayInputStream;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.Certificate;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.ECGenParameterSpec;
import java.util.Base64;
import org.json.JSONObject;

/**
 * Chaves do aparelho no AndroidKeyStore.
 *
 * <p>Duas chaves ECDSA P-256, com papéis diferentes:
 * <ul>
 *   <li><b>redemoinho-gate</b>: exige biometria ({@code setUserAuthenticationRequired(true)},
 *       AUTH_BIOMETRIC_STRONG, autorização por operação). O app não abre sem uma assinatura dela
 *       por {@link android.hardware.biometrics.BiometricPrompt}.
 *   <li><b>redemoinho-device</b>: chave do certificado de aparelho, usada no handshake mTLS. Ela não
 *       usa autorização por operação porque o handshake TLS assina fora do callback da biometria;
 *       o acesso é barrado pelo gate do app (sem desbloqueio, nenhum SSLContext é montado).
 * </ul>
 *
 * A chave privada nunca sai do Keystore; o enrollment só publica a chave pública no CSR.
 */
final class Identity {

    static final String GATE_ALIAS = "redemoinho-gate";
    static final String DEVICE_ALIAS = "redemoinho-device";

    private final KeyStore store;
    private final Vault vault;

    private Identity(KeyStore store, Vault vault) {
        this.store = store;
        this.vault = vault;
    }

    static Identity open(Context context) {
        try {
            KeyStore store = KeyStore.getInstance("AndroidKeyStore");
            store.load(null);
            return new Identity(store, new Vault(context));
        } catch (Exception e) {
            throw new IllegalStateException("Keystore indisponível", e);
        }
    }

    KeyStore store() {
        return store;
    }

    boolean enrolled() {
        return chain() != null;
    }

    /** Certificado ausente ou a menos de 7 dias do fim: hora de inscrever (ou renovar). */
    boolean needsEnrollment() {
        X509Certificate[] chain = chain();
        if (chain == null || chain.length == 0) {
            return true;
        }
        try {
            long limit = System.currentTimeMillis() + 7L * 24 * 60 * 60 * 1000;
            return chain[0].getNotAfter().getTime() < limit;
        } catch (Exception e) {
            return true;
        }
    }

    /** A cadeia emitida pela CA; null enquanto a chave só tem o certificado autoassinado. */
    X509Certificate[] chain() {
        try {
            Certificate[] chain = store.getCertificateChain(DEVICE_ALIAS);
            if (chain == null) {
                return null;
            }
            X509Certificate[] typed = new X509Certificate[chain.length];
            for (int i = 0; i < chain.length; i++) {
                typed[i] = (X509Certificate) chain[i];
            }
            return EntryState.issued(typed) ? typed : null;
        } catch (Exception e) {
            return null;
        }
    }

    /** SPKI da chave do aparelho: do certificado emitido ou do enrollment em andamento. */
    byte[] deviceSpki() throws Exception {
        X509Certificate[] chain = chain();
        if (chain != null && chain.length > 0) {
            return chain[0].getPublicKey().getEncoded();
        }
        JSONObject state = vault.load();
        String saved = state.optString("spki", "");
        if (!saved.isEmpty() && exists(DEVICE_ALIAS)) {
            return Base64.getDecoder().decode(saved);
        }
        if (exists(DEVICE_ALIAS)) {
            store.deleteEntry(DEVICE_ALIAS);  // chave sem CSR conhecido: começa do zero
        }
        KeyPair pair = generate(DEVICE_ALIAS, false);
        state.put("spki", Base64.getEncoder().encodeToString(pair.getPublic().getEncoded()));
        vault.save(state);
        return pair.getPublic().getEncoded();
    }

    PrivateKey devicePrivate() throws Exception {
        if (!exists(DEVICE_ALIAS)) {
            deviceSpki();
        }
        return (PrivateKey) store.getKey(DEVICE_ALIAS, null);
    }

    /** Instala o certificado emitido na entrada do Keystore, junto da chave do aparelho. */
    void install(String certificatePem) throws Exception {
        X509Certificate certificate = (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(Pem.decode(certificatePem)));
        PrivateKey key = devicePrivate();
        byte[] spki = certificate.getPublicKey().getEncoded();
        if (!java.util.Arrays.equals(spki, deviceSpki())) {
            throw new IllegalArgumentException("certificado de outra chave");
        }
        // Renovação só troca a cadeia: a chave do aparelho continua a mesma.
        store.setKeyEntry(DEVICE_ALIAS, key, null, new Certificate[] {certificate});
        JSONObject state = vault.load();
        state.put("certificate", certificatePem);
        vault.save(state);
    }

    /**
     * Esquece o certificado e o pedido deste aparelho, para inscrever de novo depois de revogado.
     * A chave biométrica do gate fica; a chave do aparelho é refeita no próximo enrollment.
     */
    void reset() {
        try {
            if (store.containsAlias(DEVICE_ALIAS)) {
                store.deleteEntry(DEVICE_ALIAS);
            }
        } catch (Exception e) {
            // sem a chave antiga o próximo CSR gera outra; o estado selado é o que importa
        }
        JSONObject state = vault.load();
        state.remove("nonce");
        state.remove("csr");
        state.remove("device");
        state.remove("spki");
        state.remove("certificate");
        state.remove("state");
        state.remove("gate_ready");
        state.remove("revoked");
        vault.save(state);
    }

    /** Assinatura do desbloqueio: o CryptoObject do BiometricPrompt autoriza esta operação. */
    Signature gateSignature() throws Exception {
        try {
            return signer(GATE_ALIAS);
        } catch (KeyPermanentlyInvalidatedException e) {
            store.deleteEntry(GATE_ALIAS);  // biometria trocada: a chave antiga não abre mais
            return signer(GATE_ALIAS);
        }
    }

    private Signature signer(String alias) throws Exception {
        if (!exists(alias)) {
            generate(alias, true);
        }
        Signature signature = Signature.getInstance("SHA256withECDSA");
        signature.initSign((PrivateKey) store.getKey(alias, null));
        return signature;
    }

    private boolean exists(String alias) {
        try {
            return store.getKey(alias, null) != null;
        } catch (Exception e) {
            return false;
        }
    }

    private KeyPair generate(String alias, boolean biometric) throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
        KeyGenParameterSpec.Builder builder = new KeyGenParameterSpec.Builder(alias,
                KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256, KeyProperties.DIGEST_NONE);
        if (biometric) {
            builder.setUserAuthenticationRequired(true);
            builder.setInvalidatedByBiometricEnrollment(false);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                builder.setUserAuthenticationParameters(0,
                        KeyProperties.AUTH_BIOMETRIC_STRONG);
            } else {
                builder.setUserAuthenticationValidityDurationSeconds(-1);
            }
        }
        generator.initialize(builder.build());
        return generator.generateKeyPair();
    }
}
