package stream.redemoinho.painel;

import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;

/**
 * Sonda de teste (não entra no APK): faz o handshake mTLS com o mesmo {@link Tls} do app.
 *
 * Uso: java stream.redemoinho.painel.TlsProbe chave.p12 senha alias ca.pem host porta
 * O primeiro argumento "-" desliga o certificado de cliente (teste negativo).
 */
public final class TlsProbe {

    private TlsProbe() {}

    public static void main(String[] args) throws Exception {
        boolean withKey = !"-".equals(args[0]);
        KeyStore store = null;
        if (withKey) {
            store = KeyStore.getInstance("PKCS12");
            try (InputStream in = new FileInputStream(args[0])) {
                store.load(in, args[1].toCharArray());
            }
        }
        InputStream ca = "-".equals(args[3]) ? null : new FileInputStream(args[3]);
        SSLContext context = withKey
                ? Tls.context(store, args[2], args[1].toCharArray(), ca)
                : Tls.context(null, null, ca);
        try (SSLSocket socket = (SSLSocket) context.getSocketFactory()
                .createSocket(args[4], Integer.parseInt(args[5]))) {
            socket.startHandshake();
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
            System.out.println("PEER:" + reader.readLine());
        }
    }
}
