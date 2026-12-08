package stream.redemoinho.panel;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Projeção dimétrica 2:1 e hit-test do mapa da rede. Dono único da geometria.
 *
 * <p>A câmera fica a noroeste: a casa embaixo (perto) e a provedora no alto (longe). A matriz é
 * {@code sx = ox + (x - y)·tw/2} e {@code sy = oy - (x + y)·th/2 - z·zh}, com {@code th = zh = tw/2}.
 * Nenhum outro trecho do app recalcula posição de nó; o desenho pede as faces aqui e o toque usa
 * {@link #hitTest}. Unidades são as mesmas da projeção (dp na tela, células no mundo).
 */
final class NetmapGeometry {

    static final float TW = 120f;
    static final float PAD = 24f;
    static final float MIN_HIT = 48f;
    static final float PROVIDER_Z = 2f;
    private static final float MIN_ZOOM = 0.5f;
    private static final float MAX_ZOOM = 3f;

    /** Pegada X x Y e altura Z, em células. */
    static final class Spec {
        final float width;
        final float depth;
        final float height;

        Spec(float width, float depth, float height) {
            this.width = width;
            this.depth = depth;
            this.height = height;
        }
    }

    private static final Map<String, Spec> SHAPES = new LinkedHashMap<>();

    static {
        SHAPES.put("provider", new Spec(1.4f, 1.4f, 0.25f));
        SHAPES.put("modem", new Spec(1.6f, 0.9f, 0.6f));
        SHAPES.put("router", new Spec(0.9f, 0.9f, 0.7f));
        SHAPES.put("switch", new Spec(1.0f, 0.6f, 0.4f));
        SHAPES.put("nas", new Spec(1.4f, 0.9f, 1.1f));
        SHAPES.put("desktop", new Spec(0.8f, 0.8f, 1.1f));
        SHAPES.put("vps", new Spec(0.8f, 0.8f, 1.4f));
        SHAPES.put("kvm", new Spec(1.0f, 0.8f, 0.8f));
        SHAPES.put("phone", new Spec(0.45f, 0.8f, 0.15f));
        SHAPES.put("tv", new Spec(1.3f, 0.7f, 0.6f));
        SHAPES.put("printer", new Spec(1.0f, 0.8f, 0.7f));
        SHAPES.put("ups", new Spec(0.9f, 0.9f, 1.0f));
        SHAPES.put("generic", new Spec(0.8f, 0.8f, 0.7f));
    }

    static final class Projection {
        final float ox;
        final float oy;
        final float tile;
        final float zoom;

        Projection(float ox, float oy, float tile, float zoom) {
            this.ox = ox;
            this.oy = oy;
            this.tile = tile;
            this.zoom = zoom;
        }

        float tw() {
            return tile * zoom;
        }

        float th() {
            return tw() / 2f;
        }

        float zh() {
            return th();
        }

        float[] project(float x, float y, float z) {
            return new float[] {
                ox + (x - y) * tw() / 2f,
                oy - (x + y) * th() / 2f - z * zh(),
            };
        }

        float[] unprojectGround(float sx, float sy) {
            float a = 2f * (sx - ox) / tw();
            float b = 2f * (oy - sy) / th();
            return new float[] {(a + b) / 2f, (b - a) / 2f};
        }
    }

    /** Projeção ajustada mais o tamanho do desenho na tela. */
    static final class Fit {
        final Projection projection;
        final float width;
        final float height;

        Fit(Projection projection, float width, float height) {
            this.projection = projection;
            this.width = width;
            this.height = height;
        }
    }

    private NetmapGeometry() {}

    static Spec spec(String shape) {
        Spec spec = SHAPES.get(shape);
        return spec == null ? SHAPES.get("generic") : spec;
    }

    static float bodyZ(NetmapNode node) {
        return node.z + ("provider".equals(node.shape) ? PROVIDER_Z : 0f);
    }

    static float[] baseCenter(NetmapNode node) {
        Spec spec = spec(node.shape);
        return new float[] {node.x + spec.width / 2f, node.y + spec.depth / 2f, node.z};
    }

    static float[] topCenter(NetmapNode node) {
        Spec spec = spec(node.shape);
        return new float[] {
            node.x + spec.width / 2f,
            node.y + spec.depth / 2f,
            bodyZ(node) + spec.height,
        };
    }

    static float depthKey(NetmapNode node) {
        float[] center = baseCenter(node);
        return center[0] + center[1];
    }

    /** Do longe para o perto; empate estável por X, Z e id. */
    static List<NetmapNode> drawOrder(List<NetmapNode> nodes) {
        List<NetmapNode> ordered = new ArrayList<>(nodes);
        Collections.sort(ordered, new Comparator<NetmapNode>() {
            @Override
            public int compare(NetmapNode first, NetmapNode second) {
                int depth = Float.compare(depthKey(second), depthKey(first));
                if (depth != 0) {
                    return depth;
                }
                int x = Float.compare(first.x, second.x);
                if (x != 0) {
                    return x;
                }
                int z = Float.compare(first.z, second.z);
                return z != 0 ? z : first.id.compareTo(second.id);
            }
        });
        return ordered;
    }

    /** Ordem das arestas: a mais longe (centro) primeiro. */
    static List<NetmapEdge> edgeOrder(List<NetmapEdge> edges, List<NetmapNode> nodes) {
        final Map<String, NetmapNode> byId = new LinkedHashMap<>();
        for (NetmapNode node : nodes) {
            byId.put(node.id, node);
        }
        List<NetmapEdge> ordered = new ArrayList<>(edges);
        Collections.sort(ordered, new Comparator<NetmapEdge>() {
            private float depth(NetmapEdge edge) {
                NetmapNode from = byId.get(edge.from);
                NetmapNode to = byId.get(edge.to);
                if (from == null || to == null) {
                    return 0f;
                }
                return (depthKey(from) + depthKey(to)) / 2f;
            }

            @Override
            public int compare(NetmapEdge first, NetmapEdge second) {
                int depth = Float.compare(depth(second), depth(first));
                return depth != 0 ? depth : first.id.compareTo(second.id);
            }
        });
        return ordered;
    }

    static float[][] topFace(NetmapNode node, Projection projection) {
        Spec spec = spec(node.shape);
        float x = node.x;
        float y = node.y;
        float z = bodyZ(node) + spec.height;
        return new float[][] {
            projection.project(x, y, z),
            projection.project(x + spec.width, y, z),
            projection.project(x + spec.width, y + spec.depth, z),
            projection.project(x, y + spec.depth, z),
        };
    }

    static float[][] westFace(NetmapNode node, Projection projection) {
        Spec spec = spec(node.shape);
        float x = node.x;
        float y = node.y;
        float z = bodyZ(node);
        return new float[][] {
            projection.project(x, y, z),
            projection.project(x, y + spec.depth, z),
            projection.project(x, y + spec.depth, z + spec.height),
            projection.project(x, y, z + spec.height),
        };
    }

    static float[][] northFace(NetmapNode node, Projection projection) {
        Spec spec = spec(node.shape);
        float x = node.x;
        float y = node.y;
        float z = bodyZ(node);
        return new float[][] {
            projection.project(x, y, z),
            projection.project(x + spec.width, y, z),
            projection.project(x + spec.width, y, z + spec.height),
            projection.project(x, y, z + spec.height),
        };
    }

    /** Caixa de tela para o toque, ampliada para o alvo mínimo. */
    static float[] hitBox(NetmapNode node, Projection projection) {
        float left = Float.MAX_VALUE;
        float top = Float.MAX_VALUE;
        float right = -Float.MAX_VALUE;
        float bottom = -Float.MAX_VALUE;
        float[][][] faces = {topFace(node, projection), westFace(node, projection),
            northFace(node, projection)};
        for (float[][] face : faces) {
            for (float[] point : face) {
                left = Math.min(left, point[0]);
                right = Math.max(right, point[0]);
                top = Math.min(top, point[1]);
                bottom = Math.max(bottom, point[1]);
            }
        }
        if (right - left < MIN_HIT) {
            float grow = (MIN_HIT - (right - left)) / 2f;
            left -= grow;
            right += grow;
        }
        if (bottom - top < MIN_HIT) {
            float grow = (MIN_HIT - (bottom - top)) / 2f;
            top -= grow;
            bottom += grow;
        }
        return new float[] {left, top, right, bottom};
    }

    /** Nó mais perto sob o ponto, na mesma ordem do pintor invertida. */
    static NetmapNode hitTest(List<NetmapNode> nodes, Projection projection, float x, float y) {
        List<NetmapNode> ordered = drawOrder(nodes);
        for (int i = ordered.size() - 1; i >= 0; i--) {
            NetmapNode node = ordered.get(i);
            float[] box = hitBox(node, projection);
            if (x >= box[0] && x <= box[2] && y >= box[1] && y <= box[3]) {
                return node;
            }
        }
        return null;
    }

    /** Ajusta o desenho inteiro na viewport, com o zoom preso entre 0,5 e 3. */
    static Fit fit(List<NetmapNode> nodes, float viewWidth, float viewHeight) {
        Projection base = new Projection(0f, 0f, TW, 1f);
        float minX = Float.MAX_VALUE;
        float minY = Float.MAX_VALUE;
        float maxX = -Float.MAX_VALUE;
        float maxY = -Float.MAX_VALUE;
        for (NetmapNode node : nodes) {
            float[][][] faces = {topFace(node, base), westFace(node, base), northFace(node, base)};
            for (float[][] face : faces) {
                for (float[] point : face) {
                    minX = Math.min(minX, point[0]);
                    minY = Math.min(minY, point[1]);
                    maxX = Math.max(maxX, point[0]);
                    maxY = Math.max(maxY, point[1]);
                }
            }
        }
        if (nodes.isEmpty()) {
            return new Fit(base, 0f, 0f);
        }
        float contentWidth = Math.max(1f, maxX - minX);
        float contentHeight = Math.max(1f, maxY - minY);
        float usableWidth = Math.max(1f, viewWidth - 2f * PAD);
        float usableHeight = Math.max(1f, viewHeight - 2f * PAD);
        float zoom = Math.min(usableWidth / contentWidth, usableHeight / contentHeight);
        zoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, zoom));
        float ox = (viewWidth - contentWidth * zoom) / 2f - minX * zoom;
        float oy = (viewHeight - contentHeight * zoom) / 2f - minY * zoom;
        return new Fit(new Projection(ox, oy, TW, zoom), contentWidth * zoom,
                contentHeight * zoom);
    }
}
