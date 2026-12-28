package stream.redemoinho.app;

import java.util.ArrayList;
import java.util.List;

/**
 * Sonda de teste (não entra no APK): projeção dimétrica, ordem, hit-test e estado para papel de cor.
 *
 * <p>Uso: {@code java stream.redemoinho.app.NetmapGeometryProbe}. Sai com erro quando a geometria
 * ou a tabela de estado divergem do protótipo em {@code services/local-server/netmap/proto/}.
 */
public final class NetmapGeometryProbe {

    private NetmapGeometryProbe() {}

    public static void main(String[] args) {
        projection();
        inverse();
        zoom();
        orderAndHit();
        states();
        System.out.println("OK");
    }

    private static void projection() {
        NetmapGeometry.Projection projection =
                new NetmapGeometry.Projection(100f, 500f, 120f, 1f);
        check(projection.project(0f, 0f, 0f), 100f, 500f, "origem");
        check(projection.project(1f, 0f, 0f), 160f, 470f, "leste sobe à direita");
        check(projection.project(0f, 1f, 0f), 40f, 470f, "sul sobe à esquerda");
        check(projection.project(0f, 0f, 1f), 100f, 440f, "cima sobe reto");
    }

    private static void inverse() {
        NetmapGeometry.Projection projection =
                new NetmapGeometry.Projection(37f, 611f, 96f, 1.5f);
        float[][] ground = {{0f, 0f}, {1f, 0f}, {0f, 1f}, {-3.5f, 2.25f}, {4f, -1.5f}};
        for (float[] point : ground) {
            float[] screen = projection.project(point[0], point[1], 0f);
            float[] back = projection.unprojectGround(screen[0], screen[1]);
            check(back, point[0], point[1], "inversa no chão");
        }
    }

    private static void zoom() {
        NetmapGeometry.Projection base = new NetmapGeometry.Projection(0f, 0f, 120f, 1f);
        NetmapGeometry.Projection zoomed = new NetmapGeometry.Projection(0f, 0f, 120f, 2f);
        float[][] points = {{1f, 0f, 0f}, {0f, 1f, 0f}, {0f, 0f, 1f}};
        for (float[] point : points) {
            float[] first = base.project(point[0], point[1], point[2]);
            float[] second = zoomed.project(point[0], point[1], point[2]);
            check(second, first[0] * 2f, first[1] * 2f, "zoom escala a matriz");
        }
    }

    private static void orderAndHit() {
        List<NetmapNode> nodes = nodes();
        List<NetmapNode> ordered = NetmapGeometry.drawOrder(nodes);
        check("provider".equals(ordered.get(0).id), "provedora é o primeiro do longe");
        check("printer".equals(ordered.get(ordered.size() - 1).id), "impressora é a última do perto");
        NetmapGeometry.Fit fit = NetmapGeometry.fit(nodes, 800f, 600f);
        NetmapNode nas = nodes.get(3);
        float[] top = NetmapGeometry.topCenter(nas);
        float[] point = fit.projection.project(top[0], top[1], top[2]);
        NetmapNode hit = NetmapGeometry.hitTest(nodes, fit.projection, point[0], point[1]);
        check(hit != null && "nas".equals(hit.id), "hit-test devolve o NAS");
        check(NetmapGeometry.hitTest(nodes, fit.projection, 0f, 0f) == null,
                "ponto vazio não acerta nó");
    }

    private static List<NetmapNode> nodes() {
        List<NetmapNode> nodes = new ArrayList<>();
        nodes.add(NetmapNode.geometry("provider", "provider", 0f, 0f, 0f, "unknown"));
        nodes.add(NetmapNode.geometry("modem", "modem", -1f, 0f, 0f, "unknown"));
        nodes.add(NetmapNode.geometry("router", "router", -2f, 0f, 0f, "unknown"));
        nodes.add(NetmapNode.geometry("nas", "nas", -3f, 0f, 0f, "ok"));
        nodes.add(NetmapNode.geometry("printer", "printer", -3f, -1f, 0f, "off"));
        return nodes;
    }

    private static void states() {
        check("ok".equals(NetmapState.role("ok")), "ok usa o papel ok");
        check("warn".equals(NetmapState.role("warn")), "warn usa o papel warn");
        check("bad".equals(NetmapState.role("bad")), "bad usa o papel bad");
        for (String state : new String[] {"unknown", "off", "maintenance"}) {
            check("muted".equals(NetmapState.role(state)), state + " usa o papel muted");
            check(NetmapState.hollow(state), state + " é vazado");
        }
        check("\u2713".equals(NetmapState.glyph("ok")), "símbolo de ok");
        check("!".equals(NetmapState.glyph("warn")), "símbolo de warn");
        check("\u00d7".equals(NetmapState.glyph("bad")), "símbolo de bad");
        check(NetmapState.dash("unknown") != null, "unknown é tracejado");
        check(NetmapState.dash("maintenance") != null, "manutenção é pontilhada");
        check(NetmapState.dash("ok") == null, "ok é sólido");
    }

    private static void check(float[] point, float x, float y, String what) {
        if (Math.abs(point[0] - x) > 0.001f || Math.abs(point[1] - y) > 0.001f) {
            throw new AssertionError(what + ": esperado (" + x + ", " + y + "), veio ("
                    + point[0] + ", " + point[1] + ")");
        }
    }

    private static void check(boolean condition, String what) {
        if (!condition) {
            throw new AssertionError(what);
        }
    }
}
