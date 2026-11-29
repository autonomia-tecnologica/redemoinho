package stream.redemoinho.alerts;

/**
 * Teste da lógica pura da sessão (TokenLife), na JVM, sem Android. Rodar: ver README do app ("Testes na JVM").
 * Sai com 1 se algum critério falhar.
 */
public final class TokenLifeTest {
    private static int falhas = 0;
    private static int testes = 0;

    private static void confere(String nome, boolean esperado, boolean obtido) {
        testes++;
        if (esperado != obtido) {
            falhas++;
            System.out.println("FALHOU: " + nome + " (esperado " + esperado + ", obtido " + obtido + ")");
        } else {
            System.out.println("ok: " + nome);
        }
    }

    public static void main(String[] args) {
        final long skew = 60000L;
        final long agora = 1_000_000_000L;

        // vencido -> renova: token que já venceu, ou vence dentro do skew, pede renovação antes de usar
        confere("vencido (passou da validade) renova", true, TokenLife.needsRefresh(agora - 1, agora, skew));
        confere("vence dentro do skew renova", true, TokenLife.needsRefresh(agora + skew - 1, agora, skew));
        confere("vence exatamente no limite do skew renova", true, TokenLife.needsRefresh(agora + skew, agora, skew));
        confere("longe da validade usa o cache", false, TokenLife.needsRefresh(agora + skew + 1, agora, skew));

        // 401/302 do recurso -> invalida, renova, tenta 1 vez (MAX_ATTEMPTS = 2: 1a negada, 2a é a última)
        confere("negado na 1a tentativa tenta de novo", true, TokenLife.shouldRetry(true, 0));
        confere("negado na 2a tentativa não tenta mais", false, TokenLife.shouldRetry(true, 1));
        confere("ok não tenta de novo", false, TokenLife.shouldRetry(false, 0));
        confere("erro que não é negação não tenta de novo", false, TokenLife.shouldRetry(false, 1));

        System.out.println(testes + " testes, " + falhas + " falhas");
        System.exit(falhas == 0 ? 0 : 1);
    }
}
