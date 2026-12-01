package stream.redemoinho.painel;

import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Envelope AES-GCM do estado do enrollment.
 *
 * O payload (nonce, CSR e certificado emitido) nunca é gravado em claro: ele é selado com a chave
 * AES-256 do Keystore. O IV aleatório de 12 bytes vai na frente do texto cifrado e a etiqueta de
 * 128 bits fecha o envelope.
 */
final class Envelope {

    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    private Envelope() {}

    static String seal(SecretKey key, byte[] plain, byte[] aad) throws GeneralSecurityException {
        byte[] iv = new byte[IV_BYTES];
        new SecureRandom().nextBytes(iv);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, iv));
        cipher.updateAAD(aad);
        byte[] sealed = cipher.doFinal(plain);
        byte[] out = new byte[IV_BYTES + sealed.length];
        System.arraycopy(iv, 0, out, 0, IV_BYTES);
        System.arraycopy(sealed, 0, out, IV_BYTES, sealed.length);
        return Base64.getEncoder().encodeToString(out);
    }

    static byte[] open(SecretKey key, String text, byte[] aad) throws GeneralSecurityException {
        byte[] raw = Base64.getDecoder().decode(text);
        if (raw.length <= IV_BYTES) {
            throw new GeneralSecurityException("envelope curto");
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key,
                new GCMParameterSpec(TAG_BITS, raw, 0, IV_BYTES));
        cipher.updateAAD(aad);
        return cipher.doFinal(raw, IV_BYTES, raw.length - IV_BYTES);
    }
}
