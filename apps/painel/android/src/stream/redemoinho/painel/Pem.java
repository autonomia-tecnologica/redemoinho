package stream.redemoinho.painel;

import java.util.Base64;

/**
 * PEM (RFC 7468) sem biblioteca externa.
 *
 * O CSR sai em PEM para o desktop e o certificado emitido chega em PEM. O Android nem sempre
 * aceita PEM direto no {@code CertificateFactory}, então o corpo é decodificado aqui.
 */
final class Pem {

    private Pem() {}

    static String encode(String label, byte[] der) {
        String body = Base64.getMimeEncoder(64, new byte[] {'\n'}).encodeToString(der);
        return "-----BEGIN " + label + "-----\n" + body + "\n-----END " + label + "-----\n";
    }

    /** Decodifica o primeiro bloco PEM do texto; sem cabeçalho, assume DER em base64. */
    static byte[] decode(String text) {
        StringBuilder body = new StringBuilder();
        for (String line : text.split("\n")) {
            String clean = line.trim();
            if (clean.isEmpty() || clean.startsWith("-----")) {
                continue;
            }
            body.append(clean);
        }
        return Base64.getDecoder().decode(body.toString());
    }
}
