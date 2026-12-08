package stream.redemoinho.panel;

/**
 * Sonda de teste (não entra no APK): roda a máquina de estados da entrada sobre casos fixos.
 *
 * Uso: java stream.redemoinho.panel.EntryStateProbe
 */
public final class EntryStateProbe {

    private EntryStateProbe() {}

    public static void main(String[] args) {
        show("CHECKING", new EntryState.Facts().checking(true));
        show("NO_CERT", new EntryState.Facts());
        show("REQUESTING", new EntryState.Facts().requesting(true));
        show("PENDING", new EntryState.Facts().requestPending(true));
        show("REQUEST_ERROR", new EntryState.Facts().requestError(true));
        show("REVOKED", new EntryState.Facts().enrolled(true).revoked(true));
        show("EXPIRED", new EntryState.Facts().enrolled(true).expired(true)
                .biometricEnrolled(true).ready(true));
        show("NEED_BIO", new EntryState.Facts().enrolled(true)
                .biometricEnrolled(true).ready(false));
        show("NO_BIO", new EntryState.Facts().enrolled(true)
                .biometricEnrolled(false).ready(true));
        show("NO_HARDWARE", new EntryState.Facts().enrolled(true)
                .biometricHardware(false).biometricEnrolled(true).ready(true));
        show("READY", new EntryState.Facts().enrolled(true)
                .biometricEnrolled(true).ready(true));
        show("EXPIRING", new EntryState.Facts().enrolled(true)
                .biometricEnrolled(true).ready(true).expiring(true));
    }

    private static void show(String name, EntryState.Facts facts) {
        EntryState.State state = EntryState.state(facts);
        System.out.println(name + ":" + state + "/" + EntryState.action(state)
                + "/" + EntryState.gate(state) + "/" + EntryState.apps(state));
    }
}
