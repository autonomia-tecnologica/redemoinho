package stream.redemoinho.app;

import java.io.IOException;
import java.io.InputStream;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.Principal;
import java.security.PrivateKey;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import javax.net.ssl.KeyManager;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLEngine;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509ExtendedKeyManager;

/**
 * SSLContext do Redemoinho: mTLS com a chave do Keystore e confiança restrita à CA do Redemoinho.
 *
 * O {@link DeviceKeys} entrega ao handshake a chave privada do Keystore (não exportável) e a
 * cadeia do certificado emitido no enrollment. Sem CA embarcada, cai na confiança do sistema; com
 * ela, só a cadeia emitida pela CA do Redemoinho é aceita.
 */
final class Tls {

    private Tls() {}

    /**
     * @param store Keystore com a chave do aparelho (null/sem alias no enrollment, que é anônimo)
     * @param alias entrada do certificado de aparelho; null para falar sem certificado
     * @param caPem CA pública em PEM; null para a confiança do sistema
     */
    static SSLContext context(KeyStore store, String alias, InputStream caPem) throws Exception {
        return context(store, alias, null, caPem);
    }

    /**
     * A senha só existe para Keystore de arquivo (a sonda de teste); o AndroidKeyStore devolve a
     * chave com senha nula.
     */
    static SSLContext context(KeyStore store, String alias, char[] password, InputStream caPem)
            throws Exception {
        KeyManager[] keys = alias == null ? null
                : new KeyManager[] {new DeviceKeys(store, alias, password)};
        TrustManagerFactory tmf = TrustManagerFactory.getInstance(
                TrustManagerFactory.getDefaultAlgorithm());
        if (caPem == null) {
            tmf.init((KeyStore) null);  // CA do sistema (o build embarca a do Redemoinho)
        } else {
            tmf.init(trustStore(read(caPem)));
        }
        SSLContext context = SSLContext.getInstance("TLS");
        context.init(keys, tmf.getTrustManagers(), null);
        return context;
    }

    static KeyStore trustStore(byte[] caPem) throws Exception {
        KeyStore trust = KeyStore.getInstance(KeyStore.getDefaultType());
        trust.load(null, null);
        CertificateFactory factory = CertificateFactory.getInstance("X.509");
        X509Certificate certificate = (X509Certificate) factory.generateCertificate(
                new java.io.ByteArrayInputStream(Pem.decode(new String(caPem, StandardCharsets.UTF_8))));
        trust.setCertificateEntry("redemoinho-ca", certificate);
        return trust;
    }

    private static byte[] read(InputStream in) throws IOException {
        try (InputStream source = in) {
            return source.readAllBytes();
        }
    }

    /** Entrega a chave do Keystore ao handshake; a chave privada não é exportada. */
    private static final class DeviceKeys extends X509ExtendedKeyManager {
        private final KeyStore store;
        private final String alias;
        private final char[] password;

        DeviceKeys(KeyStore store, String alias, char[] password) {
            this.store = store;
            this.alias = alias;
            this.password = password;
        }

        @Override
        public String chooseClientAlias(String[] keyTypes, Principal[] issuers, Socket socket) {
            return alias;
        }

        @Override
        public String[] getClientAliases(String keyType, Principal[] issuers) {
            return new String[] {alias};
        }

        @Override
        public String chooseServerAlias(String keyType, Principal[] issuers, Socket socket) {
            return null;
        }

        @Override
        public String chooseEngineClientAlias(String[] keyTypes, Principal[] issuers,
                SSLEngine engine) {
            return alias;
        }

        @Override
        public String chooseEngineServerAlias(String keyType, Principal[] issuers,
                SSLEngine engine) {
            return null;
        }

        @Override
        public String[] getServerAliases(String keyType, Principal[] issuers) {
            return null;
        }

        @Override
        public X509Certificate[] getCertificateChain(String name) {
            if (!alias.equals(name)) {
                return null;
            }
            try {
                java.security.cert.Certificate[] chain = store.getCertificateChain(alias);
                if (chain == null) {
                    return null;
                }
                X509Certificate[] typed = new X509Certificate[chain.length];
                for (int i = 0; i < chain.length; i++) {
                    typed[i] = (X509Certificate) chain[i];
                }
                return typed;
            } catch (Exception e) {
                return null;
            }
        }

        @Override
        public PrivateKey getPrivateKey(String name) {
            if (!alias.equals(name)) {
                return null;
            }
            try {
                return (PrivateKey) store.getKey(alias, password);
            } catch (Exception e) {
                return null;
            }
        }
    }
}
