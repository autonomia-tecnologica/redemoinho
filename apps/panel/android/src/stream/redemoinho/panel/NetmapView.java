package stream.redemoinho.panel;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.MotionEvent;
import android.view.View;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import stream.redemoinho.luna.Luna;

/**
 * Canvas nativo do mapa isométrico da rede.
 *
 * <p>Desenha as arestas do longe para o perto e depois os corpos, com a cor derivada do estado
 * ({@link NetmapState}); a geometria e o hit-test são de {@link NetmapGeometry}. Não há limiar,
 * posição nem escolha de cor de estado aqui: o app só traduz o papel para a paleta do Luna.
 */
final class NetmapView extends View {

    interface Listener {
        void onSelect(NetmapNode node);
    }

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint halo = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final float density;
    private final float scaledDensity;

    private NetmapGraph graph = NetmapGraph.empty();
    private NetmapGeometry.Projection projection;
    private Listener listener;
    private String selectedId;

    NetmapView(Context context) {
        super(context);
        density = getResources().getDisplayMetrics().density;
        scaledDensity = getResources().getDisplayMetrics().scaledDensity;
        setBackgroundColor(Luna.PALETTE.bg);
        setFocusable(true);
        setClickable(true);
        setContentDescription(getContext().getString(R.string.netmap_a11y));
    }

    void setListener(Listener listener) {
        this.listener = listener;
    }

    void setGraph(NetmapGraph graph) {
        this.graph = graph == null ? NetmapGraph.empty() : graph;
        this.selectedId = null;
        this.projection = null;
        requestLayout();
        invalidate();
    }

    void setSelected(String id) {
        selectedId = id;
        invalidate();
    }

    @Override
    protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        projection = null;
    }

    private NetmapGeometry.Projection projection() {
        if (projection == null) {
            NetmapGeometry.Fit fit = NetmapGeometry.fit(graph.nodes,
                    Math.max(1, getWidth()), Math.max(1, getHeight()));
            projection = fit.projection;
        }
        return projection;
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (graph.nodes.isEmpty()) {
            return;
        }
        NetmapGeometry.Projection projection = projection();
        Map<String, NetmapNode> byId = new LinkedHashMap<>();
        for (NetmapNode node : graph.nodes) {
            byId.put(node.id, node);
        }
        drawEdges(canvas, projection, byId);
        for (NetmapNode node : NetmapGeometry.drawOrder(graph.nodes)) {
            drawNode(canvas, projection, node);
        }
    }

    private void drawEdges(Canvas canvas, NetmapGeometry.Projection projection,
            Map<String, NetmapNode> byId) {
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
        List<NetmapEdge> edges = NetmapGeometry.edgeOrder(graph.edges, graph.nodes);
        for (NetmapEdge edge : edges) {
            NetmapNode from = byId.get(edge.from);
            NetmapNode to = byId.get(edge.to);
            if (from == null || to == null) {
                continue;
            }
            float[] start = NetmapGeometry.baseCenter(from);
            float[] end = NetmapGeometry.baseCenter(to);
            float[] first = projection.project(start[0], start[1], 0.02f);
            float[] corner = projection.project(end[0], start[1], 0.02f);
            float[] last = projection.project(end[0], end[1], 0.02f);
            path.reset();
            path.moveTo(first[0], first[1]);
            path.lineTo(corner[0], corner[1]);
            path.lineTo(last[0], last[1]);
            stroke.setColor(colorFor(edge.state));
            stroke.setStrokeWidth(dp("bad".equals(edge.state) ? 3f : 2f));
            stroke.setPathEffect(dash(edge.state));
            canvas.drawPath(path, stroke);
        }
        stroke.setPathEffect(null);
    }

    private void drawNode(Canvas canvas, NetmapGeometry.Projection projection, NetmapNode node) {
        if ("provider".equals(node.shape)) {
            float[] center = NetmapGeometry.baseCenter(node);
            float[] top = projection.project(center[0], center[1], NetmapGeometry.PROVIDER_Z);
            float[] bottom = projection.project(center[0], center[1], 0f);
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setColor(Luna.PALETTE.muted);
            stroke.setStrokeWidth(dp(2f));
            stroke.setPathEffect(null);
            canvas.drawLine(top[0], top[1], bottom[0], bottom[1], stroke);
        }
        int stateColor = colorFor(node.state);
        boolean solid = NetmapState.isSolid(node.state);
        int topFill = solid ? stateColor : Luna.PALETTE.surface;
        int westFill = blend(topFill, Luna.PALETTE.bg, solid ? 0.35f : 0.4f);
        int northFill = blend(topFill, Luna.PALETTE.bg, solid ? 0.5f : 0.55f);
        drawFace(canvas, NetmapGeometry.topFace(node, projection), topFill);
        drawFace(canvas, NetmapGeometry.westFace(node, projection), westFill);
        drawFace(canvas, NetmapGeometry.northFace(node, projection), northFill);

        stroke.setStyle(Paint.Style.STROKE);
        stroke.setColor(solid ? stateColor : Luna.PALETTE.muted);
        stroke.setStrokeWidth(dp("bad".equals(node.state) ? 2.5f : 1.5f));
        stroke.setPathEffect(dash(node.state));
        outline(canvas, NetmapGeometry.topFace(node, projection));
        outline(canvas, NetmapGeometry.westFace(node, projection));
        outline(canvas, NetmapGeometry.northFace(node, projection));
        if (node.id.equals(selectedId)) {
            stroke.setColor(Luna.PALETTE.accent);
            stroke.setStrokeWidth(dp(3f));
            stroke.setPathEffect(null);
            outline(canvas, NetmapGeometry.topFace(node, projection));
        }
        stroke.setPathEffect(null);
        drawBadge(canvas, projection, node, solid, stateColor);
        drawLabel(canvas, projection, node);
    }

    private void drawFace(Canvas canvas, float[][] points, int color) {
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(color);
        path.reset();
        moveTo(points[0]);
        for (int i = 1; i < points.length; i++) {
            path.lineTo(points[i][0], points[i][1]);
        }
        path.close();
        canvas.drawPath(path, fill);
    }

    private void outline(Canvas canvas, float[][] points) {
        path.reset();
        moveTo(points[0]);
        for (int i = 1; i < points.length; i++) {
            path.lineTo(points[i][0], points[i][1]);
        }
        path.close();
        canvas.drawPath(path, stroke);
    }

    private void moveTo(float[] point) {
        path.moveTo(point[0], point[1]);
    }

    private void drawBadge(Canvas canvas, NetmapGeometry.Projection projection, NetmapNode node,
            boolean solid, int stateColor) {
        float[] top = NetmapGeometry.topCenter(node);
        float[] anchor = projection.project(top[0], top[1], top[2]);
        float cx = anchor[0];
        float cy = anchor[1] - dp(18f);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(solid ? stateColor : Luna.PALETTE.surface);
        canvas.drawCircle(cx, cy, dp(11f), fill);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setColor(solid ? stateColor : Luna.PALETTE.muted);
        stroke.setStrokeWidth(dp(2f));
        stroke.setPathEffect(dash(node.state));
        canvas.drawCircle(cx, cy, dp(11f), stroke);
        stroke.setPathEffect(null);
        text.setStyle(Paint.Style.FILL);
        text.setTextAlign(Paint.Align.CENTER);
        text.setTextSize(scaledDensity * 13f);
        text.setTypeface(Luna.typeface(Luna.STATE_WEIGHT));
        text.setColor(solid ? Luna.PALETTE.bg : Luna.PALETTE.muted);
        canvas.drawText(NetmapState.glyph(node.state), cx, cy + dp(4f), text);
    }

    private void drawLabel(Canvas canvas, NetmapGeometry.Projection projection, NetmapNode node) {
        float[] base = NetmapGeometry.baseCenter(node);
        float[] anchor = projection.project(base[0], base[1], base[2]);
        float x = anchor[0];
        float y = anchor[1] + dp(22f);
        text.setStyle(Paint.Style.FILL);
        text.setTextAlign(Paint.Align.CENTER);
        text.setTextSize(scaledDensity * 13f);
        text.setTypeface(Luna.typeface(Luna.BODY_WEIGHT));
        halo.setStyle(Paint.Style.STROKE);
        halo.setTextAlign(Paint.Align.CENTER);
        halo.setTextSize(scaledDensity * 13f);
        halo.setTypeface(text.getTypeface());
        halo.setColor(Luna.PALETTE.bg);
        halo.setStrokeWidth(dp(4f));
        canvas.drawText(node.label, x, y, halo);
        text.setColor(Luna.PALETTE.text);
        canvas.drawText(node.label, x, y, text);
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (event.getAction() == MotionEvent.ACTION_UP) {
            NetmapNode node = NetmapGeometry.hitTest(graph.nodes, projection(),
                    event.getX(), event.getY());
            if (node != null) {
                selectedId = node.id;
                invalidate();
                if (listener != null) {
                    listener.onSelect(node);
                }
                performClick();
                return true;
            }
        }
        return event.getAction() == MotionEvent.ACTION_DOWN || super.onTouchEvent(event);
    }

    @Override
    public boolean performClick() {
        return super.performClick();
    }

    static int colorFor(String state) {
        Luna.Palette pal = Luna.PALETTE;
        switch (NetmapState.role(state)) {
            case "ok":
                return pal.ok;
            case "warn":
                return pal.warn;
            case "bad":
                return pal.bad;
            default:
                return pal.muted;
        }
    }

    private DashPathEffect dash(String state) {
        String dash = NetmapState.dash(state);
        if (dash == null) {
            return null;
        }
        String[] parts = dash.split(" ");
        float[] intervals = new float[parts.length];
        for (int i = 0; i < parts.length; i++) {
            intervals[i] = dp(Float.parseFloat(parts[i]));
        }
        return new DashPathEffect(intervals, 0f);
    }

    /** Mistura o papel com o fundo: a face escura nasce da mesma paleta, sem cor literal. */
    private static int blend(int first, int second, float amount) {
        float keep = 1f - amount;
        int alpha = Math.round(Color.alpha(first) * keep + Color.alpha(second) * amount);
        int red = Math.round(Color.red(first) * keep + Color.red(second) * amount);
        int green = Math.round(Color.green(first) * keep + Color.green(second) * amount);
        int blue = Math.round(Color.blue(first) * keep + Color.blue(second) * amount);
        return Color.argb(alpha, red, green, blue);
    }

    private float dp(float value) {
        return value * density;
    }
}
