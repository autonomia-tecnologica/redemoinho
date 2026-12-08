package stream.redemoinho.panel;

/** Aresta do mapa, sem Android: o View resolve os nós e desenha. */
final class NetmapEdge {

    final String id;
    final String from;
    final String to;
    final String layer;
    final String transport;
    final String label;
    final String state;

    NetmapEdge(String id, String from, String to, String layer, String transport, String label,
            String state) {
        this.id = id;
        this.from = from;
        this.to = to;
        this.layer = layer;
        this.transport = transport;
        this.label = label;
        this.state = state;
    }
}
