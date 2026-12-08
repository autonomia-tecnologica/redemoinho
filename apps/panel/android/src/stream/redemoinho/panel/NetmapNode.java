package stream.redemoinho.panel;

/** Nó do mapa, sem Android: a geometria projeta e o View desenha. */
final class NetmapNode {

    final String id;
    final String label;
    final String kind;
    final String role;
    final String shape;
    final String state;
    final String condition;
    final String since;
    final String reason;
    final String source;
    final String address;
    final String summary;
    final String docs;
    final String threats;
    final float x;
    final float y;
    final float z;

    NetmapNode(String id, String label, String kind, String role, String shape, String state,
            String condition, String since, String reason, String source, String address,
            String summary, String docs, String threats, float x, float y, float z) {
        this.id = id;
        this.label = label;
        this.kind = kind;
        this.role = role;
        this.shape = shape;
        this.state = state;
        this.condition = condition;
        this.since = since;
        this.reason = reason;
        this.source = source;
        this.address = address;
        this.summary = summary;
        this.docs = docs;
        this.threats = threats;
        this.x = x;
        this.y = y;
        this.z = z;
    }

    /** Nó só para a sonda de geometria: sem metadados de clique. */
    static NetmapNode geometry(String id, String shape, float x, float y, float z, String state) {
        return new NetmapNode(id, id, "asset", shape, shape, state, "unknown", null, null,
                "none", null, null, null, null, x, y, z);
    }
}
