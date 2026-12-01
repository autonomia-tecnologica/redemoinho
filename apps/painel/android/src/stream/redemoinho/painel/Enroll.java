package stream.redemoinho.painel;

import android.os.Build;
import java.security.PrivateKey;
import java.security.SecureRandom;
import java.security.Signature;
import java.util.Base64;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Montagem do pedido de enrollment: nonce, nome do aparelho, CSR e corpo JSON do contrato.
 *
 * O nonce é a capacidade do pedido (16 a 128 caracteres A-Z a-z 0-9 _ -) e nasce aqui, de uso
 * único. O CSR carrega o CN do aparelho e a chave pública do Keystore; a chave privada assina e
 * nunca sai do aparelho.
 */
final class Enroll {

    private Enroll() {}

    static String nonce() {
        byte[] raw = new byte[24];
        new SecureRandom().nextBytes(raw);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
    }

    /** Nome do aparelho no contrato: 1 a 64 caracteres de `[\w .:@/-]`. */
    static String deviceName() {
        String model = Build.MODEL == null ? "" : Build.MODEL;
        String clean = model.replaceAll("[^\\w .:@/-]", " ").replaceAll("\\s+", " ").trim();
        if (clean.isEmpty()) {
            clean = "celular";
        }
        return clean.length() > 48 ? clean.substring(0, 48).trim() : clean;
    }

    static String csrPem(Identity identity) throws Exception {
        final PrivateKey key = identity.devicePrivate();
        byte[] der = Csr.der(deviceName(), identity.deviceSpki(), data -> {
            Signature signature = Signature.getInstance("SHA256withECDSA");
            signature.initSign(key);
            signature.update(data);
            return signature.sign();
        });
        return Pem.encode("CERTIFICATE REQUEST", der);
    }

    static JSONObject body(String csr, String nonce, String device) throws JSONException {
        JSONObject body = new JSONObject();
        body.put("csr", csr);
        body.put("nonce", nonce);
        body.put("device", device);
        return body;
    }
}
