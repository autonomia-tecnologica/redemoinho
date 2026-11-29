package stream.redemoinho.alerts;

/**
 * Regras puras da sessão (sem Android, testáveis na JVM: tests/). O access token vence em 1 h; renova-se
 * antes (SKEW) e um pedido negado com token novo não vira "Entrar de novo" sem nova tentativa.
 */
final class TokenLife {
    /** Quantas vezes o recurso é pedido com token antes de desistir nesta rodada (invalida e renova 1 vez). */
    static final int MAX_ATTEMPTS = 2;

    private TokenLife() {}

    /** Verdadeiro se o token vence em menos de skewMs (ou já venceu): renova antes de usar. */
    static boolean needsRefresh(long expiresMs, long nowMs, long skewMs) {
        return nowMs >= expiresMs - skewMs;
    }

    /**
     * Negado (401 ou 302 para o auth) na tentativa de índice attempt (0 = primeira): invalida o token e
     * tenta de novo, até MAX_ATTEMPTS vezes. Depois disso, a rodada termina sem pedir login (o refresh é o que
     * decide "Entrar de novo").
     */
    static boolean shouldRetry(boolean denied, int attempt) {
        return denied && attempt + 1 < MAX_ATTEMPTS;
    }
}
