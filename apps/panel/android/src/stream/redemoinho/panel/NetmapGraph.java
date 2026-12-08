package stream.redemoinho.panel;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Leitura do contrato {@code GET /api/netmap}; o View só desenha o que sai daqui. */
final class NetmapGraph {

    final String generatedAt;
    final String source;
    final List<NetmapNode> nodes;
    final List<NetmapEdge> edges;

    private NetmapGraph(String generatedAt, String source, List<NetmapNode> nodes,
            List<NetmapEdge> edges) {
        this.generatedAt = generatedAt;
        this.source = source;
        this.nodes = Collections.unmodifiableList(nodes);
        this.edges = Collections.unmodifiableList(edges);
    }

    static NetmapGraph empty() {
        return new NetmapGraph(null, "none", new ArrayList<>(), new ArrayList<>());
    }

    static NetmapGraph parse(JSONObject document) {
        String generatedAt = text(document, "generated_at");
        String source = text(document, "source");
        List<NetmapNode> nodes = new ArrayList<>();
        JSONArray rawNodes = document.optJSONArray("nodes");
        for (int i = 0; rawNodes != null && i < rawNodes.length(); i++) {
            JSONObject raw = rawNodes.optJSONObject(i);
            if (raw == null || text(raw, "id") == null) {
                continue;
            }
            JSONObject position = raw.optJSONObject("position");
            float x = position == null ? 0f : (float) position.optDouble("x", 0d);
            float y = position == null ? 0f : (float) position.optDouble("y", 0d);
            float z = position == null ? 0f : (float) position.optDouble("z", 0d);
            JSONObject click = raw.optJSONObject("click");
            nodes.add(new NetmapNode(
                    text(raw, "id"),
                    valueOr(text(raw, "label"), text(raw, "id")),
                    valueOr(text(raw, "kind"), "asset"),
                    valueOr(text(raw, "role"), ""),
                    valueOr(text(raw, "shape"), "generic"),
                    valueOr(text(raw, "state"), "unknown"),
                    valueOr(text(raw, "condition"), "unknown"),
                    text(raw, "since"),
                    text(raw, "reason"),
                    valueOr(text(raw, "source"), "none"),
                    text(raw, "address"),
                    click == null ? null : text(click, "summary"),
                    click == null ? null : join(click.optJSONArray("docs")),
                    click == null ? null : join(click.optJSONArray("threats")),
                    x, y, z));
        }
        List<NetmapEdge> edges = new ArrayList<>();
        JSONArray rawEdges = document.optJSONArray("edges");
        for (int i = 0; rawEdges != null && i < rawEdges.length(); i++) {
            JSONObject raw = rawEdges.optJSONObject(i);
            if (raw == null || text(raw, "from") == null || text(raw, "to") == null) {
                continue;
            }
            edges.add(new NetmapEdge(
                    valueOr(text(raw, "id"), text(raw, "from") + "-" + text(raw, "to")),
                    text(raw, "from"),
                    text(raw, "to"),
                    valueOr(text(raw, "layer"), "physical"),
                    valueOr(text(raw, "transport"), "unknown"),
                    text(raw, "label"),
                    valueOr(text(raw, "state"), "unknown")));
        }
        return new NetmapGraph(generatedAt, valueOr(source, "netmap.json"), nodes, edges);
    }

    private static String text(JSONObject object, String key) {
        if (object == null || !object.has(key) || object.isNull(key)) {
            return null;
        }
        String value = object.optString(key, "").trim();
        return value.isEmpty() ? null : value;
    }

    private static String valueOr(String value, String fallback) {
        return value == null ? fallback : value;
    }

    private static String join(JSONArray array) {
        if (array == null || array.length() == 0) {
            return null;
        }
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < array.length(); i++) {
            String item = array.optString(i, "").trim();
            if (item.isEmpty()) {
                continue;
            }
            if (text.length() > 0) {
                text.append(", ");
            }
            text.append(item);
        }
        return text.length() == 0 ? null : text.toString();
    }
}
