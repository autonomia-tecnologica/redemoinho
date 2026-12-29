package stream.redemoinho.app;

import java.io.FileInputStream;
import java.io.InputStream;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;

/**
 * Sonda de teste (não entra no APK): diz se cada certificado conta como emitido.
 *
 * Uso: java stream.redemoinho.app.IssuedProbe cert.pem...
 */
public final class IssuedProbe {

    private IssuedProbe() {}

    public static void main(String[] args) throws Exception {
        System.out.println(EntryState.issued(null));
        for (String path : args) {
            try (InputStream in = new FileInputStream(path)) {
                X509Certificate certificate = (X509Certificate)
                        CertificateFactory.getInstance("X.509").generateCertificate(in);
                System.out.println(EntryState.issued(new X509Certificate[] {certificate}));
            }
        }
    }
}
