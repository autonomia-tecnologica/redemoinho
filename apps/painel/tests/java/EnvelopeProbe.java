package stream.redemoinho.painel;

import java.nio.charset.StandardCharsets;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/**
 * Sonda de teste (não entra no APK): sela e abre o envelope no mesmo {@link Envelope} do app.
 *
 * Uso: java stream.redemoinho.painel.EnvelopeProbe
 */
public final class EnvelopeProbe {

    private EnvelopeProbe() {}

    public static void main(String[] args) throws Exception {
        KeyGenerator generator = KeyGenerator.getInstance("AES");
        generator.init(256);
        SecretKey key = generator.generateKey();
        byte[] aad = "aad-de-teste".getBytes(StandardCharsets.US_ASCII);
        String plain = "{\"nonce\":\"abc\"}";
        byte[] raw = plain.getBytes(StandardCharsets.UTF_8);
        String sealed = Envelope.seal(key, raw, aad);
        System.out.println("SEALED:" + sealed);
        System.out.println("OPEN:" + new String(Envelope.open(key, sealed, aad), StandardCharsets.UTF_8));
        System.out.println("FRESH:" + !sealed.equals(Envelope.seal(key, raw, aad)));

        char[] tampered = sealed.toCharArray();
        int middle = tampered.length / 2;
        tampered[middle] = tampered[middle] == 'A' ? 'B' : 'A';
        try {
            Envelope.open(key, new String(tampered), aad);
            System.out.println("TAMPER:aceitou");
        } catch (Exception e) {
            System.out.println("TAMPER:recusou");
        }
        try {
            Envelope.open(key, sealed, "outro".getBytes(StandardCharsets.US_ASCII));
            System.out.println("AAD:aceitou");
        } catch (Exception e) {
            System.out.println("AAD:recusou");
        }
    }
}
