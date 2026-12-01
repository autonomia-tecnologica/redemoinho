package stream.redemoinho.painel;

import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.Signature;
import java.security.spec.ECGenParameterSpec;
import java.util.Base64;

/**
 * Sonda de teste (não entra no APK): gera uma chave ECDSA P-256 fora do Keystore, monta o CSR pelo
 * mesmo {@link Csr} do app e imprime o PEM e a chave pública para o teste conferir com o openssl.
 *
 * Uso: java stream.redemoinho.painel.CsrProbe
 */
public final class CsrProbe {

    private CsrProbe() {}

    public static void main(String[] args) throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance("EC");
        generator.initialize(new ECGenParameterSpec("secp256r1"));
        KeyPair pair = generator.generateKeyPair();
        byte[] spki = pair.getPublic().getEncoded();
        byte[] der = Csr.der("celular-de-teste", spki, data -> {
            Signature signature = Signature.getInstance("SHA256withECDSA");
            signature.initSign(pair.getPrivate());
            signature.update(data);
            return signature.sign();
        });
        System.out.println(Pem.encode("CERTIFICATE REQUEST", der));
        System.out.println("SPKI:" + Base64.getEncoder().encodeToString(spki));
    }
}
