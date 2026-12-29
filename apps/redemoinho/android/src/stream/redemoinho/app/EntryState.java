package stream.redemoinho.app;

import java.security.cert.X509Certificate;

/**
 * Máquina de estados da entrada do app, sem Android: decide o estado do onboarding a partir do
 * certificado, da biometria e do pedido de enrollment.
 *
 * <p>O estado é derivado, não guardado. A mesma leitura serve para a tela, para a sonda de teste e
 * para decidir se o gate abre. O texto de cada estado fica em strings.xml; aqui ficam só o estado,
 * a ação e se o gate ou a aba Apps estão liberados.
 */
final class EntryState {

    enum State {
        CHECKING,
        NO_CERTIFICATE,
        REQUESTING,
        PENDING,
        APPROVED_NEEDS_BIOMETRIC,
        READY,
        EXPIRING,
        EXPIRED,
        REVOKED,
        REQUEST_ERROR,
        NO_BIOMETRIC,
        NO_HARDWARE
    }

    enum Action {
        NONE,
        ENROLL,
        CHECK,
        ACTIVATE_BIOMETRIC,
        OPEN_APP,
        RENEW,
        REENROLL,
        RETRY,
        OPEN_SETTINGS,
        ALERTS_ONLY
    }

    /** Fatos lidos da tela; o builder existe para a sonda montar cada caso sem posicional. */
    static final class Facts {
        boolean checking;
        boolean enrolled;
        boolean expired;
        boolean expiring;
        boolean biometricHardware = true;
        boolean biometricEnrolled;
        boolean ready;
        boolean requestPending;
        boolean requestError;
        boolean requesting;
        boolean revoked;

        Facts checking(boolean value) {
            checking = value;
            return this;
        }

        Facts enrolled(boolean value) {
            enrolled = value;
            return this;
        }

        Facts expired(boolean value) {
            expired = value;
            return this;
        }

        Facts expiring(boolean value) {
            expiring = value;
            return this;
        }

        Facts biometricHardware(boolean value) {
            biometricHardware = value;
            return this;
        }

        Facts biometricEnrolled(boolean value) {
            biometricEnrolled = value;
            return this;
        }

        Facts ready(boolean value) {
            ready = value;
            return this;
        }

        Facts requestPending(boolean value) {
            requestPending = value;
            return this;
        }

        Facts requestError(boolean value) {
            requestError = value;
            return this;
        }

        Facts requesting(boolean value) {
            requesting = value;
            return this;
        }

        Facts revoked(boolean value) {
            revoked = value;
            return this;
        }
    }

    private EntryState() {}

    /**
     * Certificado emitido pela CA da casa. O AndroidKeyStore dá a toda chave nova um certificado
     * autoassinado: ele existe desde o pedido e não é inscrição.
     */
    static boolean issued(X509Certificate[] chain) {
        return chain != null && chain.length > 0
                && !chain[0].getSubjectX500Principal().equals(chain[0].getIssuerX500Principal());
    }

    static State state(Facts facts) {
        if (facts.checking) {
            return State.CHECKING;
        }
        if (facts.requesting) {
            return State.REQUESTING;
        }
        if (facts.revoked) {
            return State.REVOKED;
        }
        if (!facts.enrolled) {
            if (facts.requestError) {
                return State.REQUEST_ERROR;
            }
            if (facts.requestPending) {
                return State.PENDING;
            }
            return State.NO_CERTIFICATE;
        }
        if (facts.expired) {
            return State.EXPIRED;
        }
        if (!facts.biometricHardware) {
            return State.NO_HARDWARE;
        }
        if (!facts.biometricEnrolled) {
            return State.NO_BIOMETRIC;
        }
        if (!facts.ready) {
            return State.APPROVED_NEEDS_BIOMETRIC;
        }
        if (facts.expiring) {
            return State.EXPIRING;
        }
        return State.READY;
    }

    static Action action(State state) {
        switch (state) {
            case NO_CERTIFICATE:
                return Action.ENROLL;
            case PENDING:
                return Action.CHECK;
            case APPROVED_NEEDS_BIOMETRIC:
                return Action.ACTIVATE_BIOMETRIC;
            case READY:
                return Action.OPEN_APP;
            case EXPIRING:
            case EXPIRED:
                return Action.RENEW;
            case REVOKED:
                return Action.REENROLL;
            case REQUEST_ERROR:
                return Action.RETRY;
            case NO_BIOMETRIC:
                return Action.OPEN_SETTINGS;
            case NO_HARDWARE:
                return Action.ALERTS_ONLY;
            default:
                return Action.NONE;
        }
    }

    /** O gate abre só com certificado, biometria e o app pronto; vencendo, abre com aviso. */
    static boolean gate(State state) {
        return state == State.READY || state == State.EXPIRING;
    }

    /** Apps não exige certificado, mas não fura o onboarding de quem já tem certificado. */
    static boolean apps(State state) {
        return state == State.NO_CERTIFICATE || state == State.REQUESTING
                || state == State.PENDING || state == State.REQUEST_ERROR
                || state == State.REVOKED || state == State.EXPIRED;
    }
}
