package stream.redemoinho.painel;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;

/**
 * CSR PKCS#10 (RFC 2986) com subject CN, assinado em ECDSA P-256/SHA-256.
 *
 * O APK não embarca biblioteca: o DER é montado à mão. A chave privada nunca sai do Keystore; o
 * {@link Signer} recebe os bytes do {@code CertificationRequestInfo} e devolve a assinatura.
 */
final class Csr {

    /** 1.2.840.10045.4.3.2: ecdsa-with-SHA256. */
    private static final byte[] OID_ECDSA_SHA256 =
            {0x2A, (byte) 0x86, 0x48, (byte) 0xCE, 0x3D, 0x04, 0x03, 0x02};
    /** 2.5.4.3: commonName. */
    private static final byte[] OID_COMMON_NAME = {0x55, 0x04, 0x03};

    interface Signer {
        byte[] sign(byte[] data) throws Exception;
    }

    private Csr() {}

    /** DER do CSR: CN no subject e a chave pública (SPKI) que o certificado vai carregar. */
    static byte[] der(String commonName, byte[] subjectPublicKeyInfo, Signer signer)
            throws Exception {
        byte[] info = sequence(
                integer(0),
                sequence(set(sequence(oid(OID_COMMON_NAME), utf8(commonName)))),
                subjectPublicKeyInfo,
                new byte[] {(byte) 0xA0, 0x00});  // attributes [0] IMPLICIT SET OF, vazio
        return sequence(info, sequence(oid(OID_ECDSA_SHA256)), bitString(signer.sign(info)));
    }

    private static byte[] integer(int value) {
        return tlv(0x02, new byte[] {(byte) value});
    }

    private static byte[] oid(byte[] body) {
        return tlv(0x06, body);
    }

    private static byte[] utf8(String text) {
        return tlv(0x0C, text.getBytes(StandardCharsets.UTF_8));
    }

    private static byte[] bitString(byte[] signature) {
        byte[] value = new byte[signature.length + 1];
        value[0] = 0x00;  // nenhum bit não usado
        System.arraycopy(signature, 0, value, 1, signature.length);
        return tlv(0x03, value);
    }

    private static byte[] set(byte[]... parts) {
        return tlv(0x31, concat(parts));
    }

    private static byte[] sequence(byte[]... parts) {
        return tlv(0x30, concat(parts));
    }

    private static byte[] tlv(int tag, byte[] value) {
        ByteArrayOutputStream out = new ByteArrayOutputStream(value.length + 6);
        out.write(tag);
        int length = value.length;
        if (length < 0x80) {
            out.write(length);
        } else {
            int bytes = length > 0xFFFFFF ? 4 : length > 0xFFFF ? 3 : length > 0xFF ? 2 : 1;
            out.write(0x80 | bytes);
            for (int shift = (bytes - 1) * 8; shift >= 0; shift -= 8) {
                out.write((length >>> shift) & 0xFF);
            }
        }
        out.write(value, 0, value.length);
        return out.toByteArray();
    }

    private static byte[] concat(byte[]... parts) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (byte[] part : parts) {
            out.write(part, 0, part.length);
        }
        return out.toByteArray();
    }
}
